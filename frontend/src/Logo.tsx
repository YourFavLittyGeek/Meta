/** The D with a magnifying glass, in the coordinates of the original drawing. */
const D = 'M212 300H364.500A119.500 119.500 0 0 1 364.500 539H261L307 496A85 85 0 1 0 257 443L212 481Z'

const Mark = () => (
  <>
    <path fill="currentColor" d={D} />
    <circle cx="341.500" cy="418.500" r="52.500" fill="none" stroke="currentColor" strokeWidth="12" />
    <rect x="-55" y="-14.500" width="110" height="29" rx="7" fill="#f0a52a" transform="translate(238.500 505.500) rotate(-41.500)" />
  </>
)

export const Icon = ({ size = 22 }: { size?: number }) => (
  <svg width={size} height={size} viewBox="182 286 306 282" aria-hidden="true"><Mark /></svg>
)

/** White letters on black, navy ones on white. The style sheet shows the one that fits the theme. */
export function Logo() {
  return (
    <div className="logo" role="img" aria-label="DALIL">
      <svg className="on-dark" viewBox="184 298 957 260" aria-hidden="true">
        <Mark />
        <path fill="currentColor" fillRule="evenodd" d="M490 523L590 329H624L721 523H679L659 480H553L532 523ZM606 373L569 448H643ZM750 329H790V489H884V523H750ZM918 329H958V523H918ZM1004 329H1044V489H1139V523H1004Z" />
      </svg>
      <svg className="on-light" viewBox="280 355 1025 265" aria-hidden="true">
        <path fill="currentColor" d="M294 357H447.500A114.500 114.500 0 0 1 447.500 586H392L417 557.900A81 81 0 1 0 346 508.500L282 576V369A12 12 0 0 1 294 357Z" />
        <circle cx="421" cy="477" r="50.500" fill="currentColor" />
        <path fill="#d19f5a" d="M361.600 532.100A81 81 0 0 0 388 551L330 612.500A17.500 17.500 0 0 1 304.500 588.500Z" />
        <path fill="currentColor" d="M553 585L671.500 369A23.500 23.500 0 0 1 712.500 369L830 585H786Q778 585 773.500 577L692 437L611 577Q606 585 598 585ZM846 378.500A21.500 21.500 0 0 1 889 378.500V545H988.500A19.500 19.500 0 0 1 988.500 584H876A30 30 0 0 1 846 554ZM1036 379A22 22 0 0 1 1080 379V564A22 22 0 0 1 1036 564ZM1130 378.500A21.500 21.500 0 0 1 1173 378.500V545H1283A19.500 19.500 0 0 1 1283 584H1160A30 30 0 0 1 1130 554Z" />
      </svg>
    </div>
  )
}
