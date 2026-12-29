/** Draws the eye of the start page: a pupil, its iris, and a thread for the papers of every topic. React decides what is in it. */
export interface Part { name: string; papers: number; from: number; wide: number }

// Silver, steel blue, blue grey, warm grey and royal blue
const COLOURS = [[.80, .79, .87], [.42, .61, .90], [.54, .59, .78], [.76, .66, .69], [.26, .41, .92]]
/** The light that moves in the eye when it is Murph who looks at you. Everything is 0 on the start page. */
export interface Glow { siri: number; flow: number; amber: number; green: number; run: number; pulse: number }
export const HOLE = .215 // the pupil, as a part of the radius
const STEPS = 24, MOST = 8 // topics at once, as many as `lift` holds in the shaders
const RESTS_AFTER = 4200 // the graphics chip is needed by the AI on this computer

const LIGHT = `
uniform float siri, flow, amber, green, run, pulse;
float lh(vec2 p){return fract(sin(dot(p,vec2(127.1,311.7)))*43758.5453);}
float ln(vec2 x){vec2 i=floor(x),f=fract(x);f=f*f*(3.-2.*f);return mix(mix(lh(i),lh(i+vec2(1,0)),f.x),mix(lh(i+vec2(0,1)),lh(i+vec2(1,1)),f.x),f.y);}
// Light of many colours that flows under the fibres. The fourth number is how much of it is here
vec4 liquid(vec2 p){
  p+=(vec2(ln(p*3.+flow*.3),ln(p*3.+9.-flow*.27))-.5)*.30; vec3 c=vec3(0); float w=0.;
  vec3 cols[6]=vec3[6](vec3(.16,.44,1.),vec3(.50,.28,1.),vec3(.08,.80,.98),vec3(1.,.26,.62),vec3(1.,.60,.12),vec3(.18,.92,.55));
  float how[6]=float[6](1.,.85,.9,.8,1.9*amber,1.9*green);
  for(int i=0;i<6;i++){float f=float(i),d=mod(f,2.)<.5?1.:-1.,an=f*1.62+flow*.5*d; vec2 at=vec2(cos(an),sin(an*1.05))*(.36+.05*sin(flow*.4+f)); float g=how[i]*exp(-dot(p-at,p-at)*13.); if(i<4)g*=1.-.55*max(amber,green); c+=cols[i]*g; w+=g;}
  return vec4(c/max(w,.001),clamp(w*1.05,0.,1.));
}`

const SHARED = `#version 300 es
precision highp float;
layout(location=0) in vec2 corner; layout(location=1) in vec4 strand; layout(location=2) in vec4 seed; layout(location=3) in vec3 tint;
uniform float lift[8], pupil, time, grow, unit, light, any; uniform float dotted;
out vec3 color; out float side, glow; out float soft;${LIGHT}
float bend(float q) {
  float a = strand.x, p = strand.y;
  // Neighbours lean the same way, so the threads fall in locks; at the edges of a topic they cross over
  float lock = sin(a * 4. + 1.7) * .17 + sin(a * 9. + 4.) * .07 + sin(a * 2.3 + time * .22) * .035;
  float own = (seed.x - .5) * .30 + sin(time * .55 + seed.y * 6.28) * .012;
  return a + (p * .16 + p * lift[int(strand.w)] * .12 + lock) * pow(q, 1.6) + own * q * q;
}
vec2 at(float t) {
  float up = lift[int(strand.w)], hole = pupil * (.25 + .75 * grow);
  float end = mix(hole, strand.z * (1. + .15 * up) * (1. - .02 * any * (1. - up)), grow);
  float rr = mix(hole, end, t), ang = bend((rr - pupil) / .8);
  return vec2(cos(ang), -sin(ang)) * rr;
}
// A thread takes the colour of the light it lies in
void tinge(vec2 p) {
  if (siri < .001) return;
  vec4 l = liquid(p); float k = siri * l.w;
  color = mix(color, light > .5 ? l.rgb * .8 : mix(l.rgb, vec3(1.), .28) * (.85 + .3 * dot(color, vec3(.33))), k * .72); glow *= 1. + k * .75;
}`
const LINE = SHARED + `
void main() {
  float up = lift[int(strand.w)], t = corner.x; vec2 a = at(t), b = at(t + .02), n = normalize(b - a); n = vec2(-n.y, n.x);
  float wide = 1.05; side = corner.y * wide; soft = .3;
  gl_Position = vec4(a + n * side * unit, 0, 1);
  float d = length(a) - pupil;
  float body = mix(.04, .235, smoothstep(0., .34, d)) * mix(1., .75, smoothstep(.3, .7, d));
  float root = exp(-max(d, 0.) * 62.);
  float quiet = 1. - .3 * any * (1. - up);
  glow = (body * (1. + .65 * up) * (.25 + 1.5 * seed.z * seed.z) + root * (.03 + .02 * up)) * quiet;
  color = light > .5 ? tint * .5 : mix(tint, vec3(.86, .92, 1.), clamp(root * .85 + up * .28, 0., 1.));
  if (light > .5) glow = min(1., glow * 1.9);
  tinge(a);
}`
const TIP = SHARED + `
void main() {
  float up = lift[int(strand.w)]; gl_Position = vec4(at(1.), 0, 1);
  float size = (.8 + seed.w * .9 + up * .7) * dotted; gl_PointSize = size + 2.; soft = size; side = 0.;
  glow = (.24 + .36 * seed.z) * (1. + 1.1 * up) * (1. - .4 * any * (1. - up)) * smoothstep(.1, .8, grow);
  color = light > .5 ? tint * .5 : mix(tint, vec3(1.), .35 + .6 * up);
  tinge(at(1.));
}`
const FRAG = (dot: boolean) => `#version 300 es
precision highp float; in vec3 color; in float side, glow, soft; uniform float light, solid; out vec4 o;
void main() { float a = ${dot ? 'smoothstep(.5, .12, length(gl_PointCoord - .5) )' : 'smoothstep(soft + .75, soft - .35, abs(side))'} * min(glow, 1.); o = vec4(color * a, a * max(light, solid * max(color.r, max(color.g, color.b)))); }`
// The pupil and the ring of tissue around it, drawn as in a close photograph of an eye
const EYE = `#version 300 es
precision highp float; in vec2 uv; uniform float pupil, grow, unit, light; uniform vec3 sector; out vec4 o;${LIGHT}
float hash(vec3 p) { p = fract(p * .3183099 + .1); p *= 17.; return fract(p.x * p.y * p.z * (p.x + p.y + p.z)); }
float noise(vec3 x) { vec3 i = floor(x), f = fract(x); f = f * f * (3. - 2. * f);
  return mix(mix(mix(hash(i), hash(i + vec3(1,0,0)), f.x), mix(hash(i + vec3(0,1,0)), hash(i + vec3(1,1,0)), f.x), f.y), mix(mix(hash(i + vec3(0,0,1)), hash(i + vec3(1,0,1)), f.x), mix(hash(i + vec3(0,1,1)), hash(i + vec3(1,1,1)), f.x), f.y), f.z); }
vec2 turn(vec2 p, float a) { return mat2(cos(a), sin(a), -sin(a), cos(a)) * p; }
// Pale threads that run along the radius: thin ridges in the noise around the circle
float threads(vec2 dir, float many, float along, float thin) { float n = noise(vec3(dir * many, along)); return pow(1. - abs(2. * n - 1.), thin); }
// The web of the iris: cells side by side around the circle. Gives the distance to the nearest thread, and the cell's own number.
vec2 web(float a, float v, float many) {
  vec2 p = vec2(a / 6.2831853 * many, v), c = floor(p), best = vec2(0), near = vec2(0); float d = 9., line = 9., id = 0.;
  for (int y = -1; y <= 1; y++) for (int x = -1; x <= 1; x++) { vec2 g = c + vec2(x, y); vec3 k = vec3(mod(g.x, many), g.y, 7.); vec2 q = g + .5 + .8 * (vec2(hash(k + .37), hash(k + 11.73)) - .5) - p; float l = dot(q, q); if (l < d) { d = l; near = q; best = g; id = hash(k + 5.1); } }
  for (int y = -2; y <= 2; y++) for (int x = -2; x <= 2; x++) { vec2 g = c + vec2(x, y); if (g == best) continue; vec3 k = vec3(mod(g.x, many), g.y, 7.); vec2 q = g + .5 + .8 * (vec2(hash(k + .37), hash(k + 11.73)) - .5) - p; line = min(line, dot(.5 * (near + q), normalize(q - near))); }
  return vec2(line, id);
}
void main() {
  float d = length(uv); if (d > .64) { o = vec4(0); return; }
  vec2 dir = uv / max(d, 1e-4); float a = atan(uv.y, uv.x), size = pupil * (.25 + .75 * grow), px = unit;
  float edge = size * (1. + .014 * (noise(vec3(dir * 1.5, 3.)) - .5) + .012 * (noise(vec3(dir * 8., 9.)) - .5));
  // Where a point lies in the tissue, 0 at the pupil and 1 at the far end. The tissue stretches when the pupil moves.
  float t = (d - edge) / (.60 - edge), hole = 1. - smoothstep(-px, px * 1.5, d - edge);
  // The fibres lie straight by the pupil and wander further out
  float loose = smoothstep(.12, .6, t), bend = (noise(vec3(dir * 4., t * 3.)) - .5) * (.07 + .05 * loose) + (noise(vec3(dir * 13., t * 7.)) - .5) * (.006 + .022 * loose);
  vec2 lean = turn(dir, bend);
  float broad = noise(vec3(lean * 11., t * 1.6)), big = threads(lean, 15., t * 2.2, 5.), mid = threads(lean, 32., t * 3. + 5., 4.), fine = threads(lean, 68., t * 4. + 9., 2.5);
  float fibre = .16 + .30 * broad + .26 * big + .30 * mid + .22 * fine;
  // Dark folds between bundles, near the pupil
  fibre *= 1. - .55 * smoothstep(.62, .78, noise(vec3(dir * 17., 20.))) * (1. - smoothstep(.15, .42, t));
  // Two sizes of web, bent so that no thread is straight
  float sway = (noise(vec3(dir * 5., t * 3. + 30.)) - .5) * .10, v = (t - .37) / .19 + (noise(vec3(dir * 2.6, 40.)) - .5) * 1.1 + 4.;
  vec2 cell = web(a + sway, v, 21.), small = web(a + sway * 1.4 + .3, v * 1.7 + 3., 38.);
  float belt = smoothstep(3.55, 4.05, v) * (1. - smoothstep(5.0, 5.9, v)) * (1. - light); // on white the hollows would be holes
  float cord = 1. - smoothstep(.0, .10, cell.x), cord2 = (1. - smoothstep(.0, .12, small.x)) * step(.45, cell.y);
  float hollow = step(.36, cell.y) * smoothstep(.05, .20, cell.x) * belt, hollow2 = step(.62, small.y) * smoothstep(.07, .22, small.x) * belt;
  fibre *= 1. - .5 * hollow; fibre *= 1. - .5 * hollow2 * (1. - hollow);
  float cords = max(cord, cord2 * .55) * belt * (.25 + 1.0 * broad * (.4 + mid));
  // Daylight falls from the left: blue there, grey and brown on the other side
  float sun = smoothstep(-.75, .95, dot(dir, normalize(vec2(-1., .25))) + (noise(vec3(dir * 3., t * 3. + 60.)) - .5) * .7);
  vec3 low = mix(vec3(.255, .235, .245), vec3(.21, .275, .37), sun), high = mix(vec3(.60, .59, .62), vec3(.60, .74, .88), sun);
  vec3 c = mix(low * .28, low, smoothstep(.05, .5, fibre)); c = mix(c, high, smoothstep(.42, 1.15, fibre)); c += high * cords * .27; c *= .82 + .42 * sun;
  // The deep shade by the pupil
  float shade = smoothstep(.015, .20, t); c = mix(vec3(.010, .012, .020), c, shade);
  // It frays out into the threads of the papers
  float cover = (1. - smoothstep(.42, .92, t)) * mix(1., smoothstep(.22, .62, fibre + cords * .4), smoothstep(.16, .52, t)) * smoothstep(.1, .6, grow);
  float glowing = 0.; if (sector.z > .001) { float b = mod(-a - sector.x, 6.2831853); glowing = sector.z * smoothstep(0., .05, b) * (1. - smoothstep(sector.y - .05, sector.y, b)); }
  c *= 1. + .55 * glowing * shade;
  c *= mix(1., .72, light);
  float add = 0.; vec3 beam = vec3(0);
  if (siri > .001) {
    vec4 l = liquid(uv); float k = siri * l.w * shade;
    if (light < .5) { float lum = dot(c, vec3(.3, .5, .2)); c = mix(c, l.rgb * (lum * 1.9 + .06), k * .70) + l.rgb * k * (.07 + .22 * fibre); }
    else c = mix(c, l.rgb * (.35 + .75 * fibre), k * .70);
    // While it thinks, light runs around the pupil
    float ed = abs(d - edge * 1.012), rim = smoothstep(max(px * 1.9, .007), 0., ed), soft = exp(-ed * ed * 900.);
    float head = mod(a - flow * 1.7, 6.2831853) / 6.2831853;
    add = (rim + soft * .45) * (run * (.10 + 1.25 * pow(head, 3.5)) + pulse * (.55 + .45 * sin(flow * 5.)) + .45 * amber + .4 * green);
    beam = mix(mix(vec3(.74, .88, 1.), vec3(1., .70, .28), clamp(amber + pulse, 0., 1.)), vec3(.45, 1., .72), green);
  }
  // The pupil itself is an opening: flat black, nothing shines in it
  c = mix(c, vec3(.002, .003, .006), hole); cover = max(cover, hole);
  o = vec4(c * cover + beam * add, max(cover, min(add, 1.)));
}`
const FULL = `#version 300 es
out vec2 uv; void main() { uv = vec2(gl_VertexID == 1 ? 3. : -1., gl_VertexID == 2 ? 3. : -1.); gl_Position = vec4(uv, 0, 1); }`
const NAMES = ['lift', 'pupil', 'time', 'grow', 'unit', 'light', 'any', 'dotted', 'sector', 'solid', 'siri', 'flow', 'amber', 'green', 'run', 'pulse'] as const
const DARK: Glow = { siri: 0, flow: 0, amber: 0, green: 0, run: 0, pulse: 0 }
type Drawing = { p: WebGLProgram; u: Record<(typeof NAMES)[number], WebGLUniformLocation | null> }

export class Eye {
  private gl: WebGL2RenderingContext
  private line: Drawing
  private tip: Drawing
  private iris: Drawing
  private lines: WebGLVertexArrayObject
  private tips: WebGLVertexArrayObject
  private none: WebGLVertexArrayObject
  private store: WebGLBuffer
  private lift = new Float32Array(MOST)
  private parts: Part[] = []
  private count = 0
  private grow: number
  private wide = 0 // how far the pupil is open
  private on = -1
  private clock = 0 // stands still while the eye rests, so that it goes on where it stopped
  private last = 0
  private woke = 0
  private frame = 0
  private r = 1

  /** `seen` hears how far the eye has opened, from 0 to 1, for the numbers that count along. */
  constructor(private canvas: HTMLCanvasElement, private calm: boolean, private seen: (open: number) => void) {
    const gl = canvas.getContext('webgl2', { alpha: true, premultipliedAlpha: true, antialias: false })
    if (!gl) throw new Error('This computer cannot draw the eye.')
    this.gl = gl
    this.grow = calm ? 1 : 0
    this.line = this.program(LINE, FRAG(false))
    this.tip = this.program(TIP, FRAG(true))
    this.iris = this.program(FULL, EYE)
    this.store = gl.createBuffer()
    this.none = gl.createVertexArray()
    this.lines = this.array(1)
    this.tips = this.array(0)
    document.addEventListener('visibilitychange', this.look)
  }

  close() {
    cancelAnimationFrame(this.frame)
    document.removeEventListener('visibilitychange', this.look)
    this.gl.getExtension('WEBGL_lose_context')?.loseContext()
  }

  /** Every topic gets threads in step with its number of papers. With `again` the eye opens once more. `full` is how many of the threads it gets. */
  show(parts: Part[], r: number, again: boolean, full = 1) {
    const { gl } = this
    this.r = r
    this.parts = parts
    this.on = -1
    this.lift.fill(0)
    if (again && !this.calm) this.grow = 0
    const size = Math.round(2 * r * Math.min(2, devicePixelRatio || 1))
    if (this.canvas.width !== size) this.canvas.width = this.canvas.height = size
    const many = Math.min(2700, 7.8 * r + 260) * full, data: number[] = []
    let seed = 11
    const rnd = () => (seed = (seed * 48271) % 2147483647) / 2147483647 // the same threads each time
    parts.forEach(({ from, wide }, k) => {
      const mine = Math.max(6, Math.round((many * wide) / (Math.PI * 2)))
      for (let i = 0; i < mine; i++) {
        const p = (i + rnd() * .8) / mine - .5
        data.push(from + wide / 2 + p * (wide - .03), p * Math.min(1.6, wide), .4 + .42 * rnd() ** 1.3, k, rnd(), rnd(), rnd(), rnd(), ...COLOURS[k % COLOURS.length])
      }
    })
    this.count = data.length / 11
    gl.bindBuffer(gl.ARRAY_BUFFER, this.store)
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(data), gl.STATIC_DRAW)
    this.wake()
  }

  point(k: number) {
    if (k === this.on) return
    this.on = k
    this.wake()
  }

  wake() {
    this.woke = performance.now()
    if (!this.frame && !document.hidden) { this.last = this.woke; this.frame = requestAnimationFrame(this.step) }
  }

  /** One moment of the eye as Murph, for a small picture elsewhere. `wide` opens the pupil. */
  portrait(light: boolean, clock: number, wide: number, glow: Glow) {
    cancelAnimationFrame(this.frame)
    this.frame = 0
    Object.assign(this, { grow: 1, clock, wide })
    this.draw(light ? 1 : 0, glow)
  }

  /** The eye as it is now, on a dark ground. It can only be copied before the next frame. */
  picture() { this.draw(0); return this.canvas }

  private look = () => { if (!document.hidden) this.wake() }

  private step = (now: number) => {
    const passed = Math.max(0, (now - this.last) / 1000), dt = Math.min(.05, passed), { lift, calm } = this
    this.last = now
    this.clock += dt
    this.grow = Math.min(1, this.grow + Math.min(.4, passed) / 1.6) // a slow computer must not show half a number for long
    let moving = this.grow < 1
    for (let k = 0; k < MOST; k++) {
      const left = (this.on === k ? 1 : 0) - lift[k]
      lift[k] += left * (calm ? 1 : Math.min(1, dt * 7))
      if (Math.abs(left) > .004) moving = true
    }
    // A pupil is never quite still. It opens slowly when something catches the eye, and closes faster
    const s = this.clock, want = calm ? 0 : Math.sin(s * .9) * .007 + Math.sin(s * 1.7 + 1) * .005 + Math.sin(s * .37) * .008 + (this.on >= 0 ? .09 : 0)
    this.wide += (want - this.wide) * Math.min(1, dt * (want > this.wide ? 2.2 : 5))
    this.draw()
    this.frame = !document.hidden && (moving || (!calm && now - this.woke < RESTS_AFTER)) ? requestAnimationFrame(this.step) : 0
  }

  private draw(light = document.documentElement.dataset.theme === 'light' ? 1 : 0, glow = DARK) { // ink on a light page: white threads would vanish
    const { gl, canvas, lift, parts, clock } = this
    const open = 1 - (1 - this.grow) ** 3, any = Math.max(...lift), pupil = HOLE * (1 + this.wide), unit = 2 / canvas.width
    gl.viewport(0, 0, canvas.width, canvas.height)
    gl.clearColor(0, 0, 0, 0)
    gl.clear(gl.COLOR_BUFFER_BIT)
    gl.enable(gl.BLEND)
    gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA)
    const shine = (u: Drawing['u']) => { gl.uniform1f(u.solid, glow === DARK ? 0 : 1); for (const [n, v] of Object.entries(glow)) gl.uniform1f(u[n as keyof Glow], v) }
    for (const { p, u } of [this.line, this.tip]) {
      gl.useProgram(p)
      shine(u)
      gl.uniform1fv(u.lift, lift)
      gl.uniform1f(u.time, this.calm ? 0 : clock)
      gl.uniform1f(u.grow, open)
      gl.uniform1f(u.pupil, pupil)
      gl.uniform1f(u.unit, unit)
      gl.uniform1f(u.light, light)
      gl.uniform1f(u.any, any)
      gl.uniform1f(u.dotted, canvas.width / (2 * this.r))
      if (p === this.line.p) { gl.bindVertexArray(this.lines); gl.drawArraysInstanced(gl.TRIANGLE_STRIP, 0, (STEPS + 1) * 2, this.count) }
      else { gl.bindVertexArray(this.tips); gl.drawArrays(gl.POINTS, 0, this.count) }
    }
    const { p, u } = this.iris, lit = parts[lift.indexOf(any)]
    gl.useProgram(p)
    gl.bindVertexArray(this.none)
    shine(u)
    gl.uniform1f(u.pupil, pupil)
    gl.uniform1f(u.grow, open)
    gl.uniform1f(u.unit, unit)
    gl.uniform1f(u.light, light)
    gl.uniform3f(u.sector, lit?.from ?? 0, lit?.wide ?? 0, lit ? any : 0)
    gl.drawArrays(gl.TRIANGLES, 0, 3)
    this.seen(this.grow)
  }

  private program(vertex: string, fragment: string): Drawing {
    const { gl } = this, p = gl.createProgram()
    for (const [type, text] of [[gl.VERTEX_SHADER, vertex], [gl.FRAGMENT_SHADER, fragment]] as const) {
      const s = gl.createShader(type)!
      gl.shaderSource(s, text)
      gl.compileShader(s)
      if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(s) ?? 'The eye cannot be drawn.')
      gl.attachShader(p, s)
    }
    gl.linkProgram(p)
    return { p, u: Object.fromEntries(NAMES.map((n) => [n, gl.getUniformLocation(p, n)])) as Drawing['u'] }
  }

  private array(every: number) {
    const { gl } = this, v = gl.createVertexArray()
    gl.bindVertexArray(v)
    if (every) {
      const strip: number[] = []
      for (let i = 0; i <= STEPS; i++) strip.push(i / STEPS, -1, i / STEPS, 1)
      gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer())
      gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(strip), gl.STATIC_DRAW)
      gl.enableVertexAttribArray(0)
      gl.vertexAttribPointer(0, 2, gl.FLOAT, false, 0, 0)
    }
    gl.bindBuffer(gl.ARRAY_BUFFER, this.store)
    let at = 0
    for (const [i, n] of [[1, 4], [2, 4], [3, 3]]) {
      gl.enableVertexAttribArray(i)
      gl.vertexAttribPointer(i, n, gl.FLOAT, false, 44, at)
      gl.vertexAttribDivisor(i, every)
      at += n * 4
    }
    return v
  }
}
