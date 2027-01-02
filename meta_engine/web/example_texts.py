"""The words of the example library: four neurology reviews. Every paper, person and number in here is made up."""

from __future__ import annotations

from typing import Any

PLACES = ("Norway", "Portugal", "Japan", "Canada", "Italy", "Chile", "Kenya", "Finland", "Austria", "India", "Greece", "Mexico", "Ireland", "Poland", "Jordan", "Spain")
FAMILIES = (
    "Almqvist", "Barzani", "Castellan", "Dorval", "Eskildsen", "Farouk", "Grimaud", "Hallbrook", "Ishikura", "Jorvik", "Kessari", "Lindqvarn", "Moravec", "Nakabe", "Okonde", "Petrosson",
    "Quillan", "Rasmune", "Sandoval-Rey", "Tamsin", "Ulverton", "Vasquillo", "Wexmore", "Yarrowby", "Zamfiran", "Abernal", "Belcourt", "Corvane", "Delmarsh", "Elmahdi", "Fennimore", "Gustavel",
)

# For every topic: its name, what is already known, what was measured, what was found, and the titles
Topic = tuple[str, str, str, str, tuple[str, ...]]

PROJECTS: list[dict[str, Any]] = [
    {
        "title": "Blood pressure control after bleeding from cerebral amyloid angiopathy",
        "ask": "Does strict blood pressure control prevent new brain bleeds in people with cerebral amyloid angiopathy? I want the number of new bleeds in each group, the country and how long people were followed.",
        "question": ("Which people exactly?", "Adults with probable CAA who already had a lobar bleed"),
        "against": ("What should it be compared with?", "Usual blood pressure targets"),
        "elements": {"population": "Adults with probable cerebral amyloid angiopathy and a lobar haemorrhage", "intervention": "Strict blood pressure control", "comparison": "Usual blood pressure targets", "outcome": "New brain bleed"},
        "include": ["Adults with probable cerebral amyloid angiopathy", "Randomised trials"],
        "exclude": ["Other causes of brain bleeding", "No blood pressure treatment", "Not a randomised trial"],
        "outcome": ("New brain bleed", "binary", "less"), "treatment": "strict control", "control": "usual targets", "event": "A new brain bleed happened",
        "numbers": [(9, 142, 17, 139), (6, 98, 13, 101), (14, 230, 22, 226), (4, 61, 9, 60), (11, 177, 15, 181), (7, 120, 16, 118), (5, 88, 7, 85), (12, 205, 21, 199)],
        "topics": [
            ("Strict blood pressure control", "Strict blood pressure control may protect fragile vessels after a lobar bleed", "systolic blood pressure at home and new bleeds", "strict blood pressure control was followed by fewer bleeds than usual targets", (
                "Strict blood pressure control after lobar bleeding", "Lower blood pressure targets and new bleeds in amyloid angiopathy", "Home blood pressure readings to guide tablets after a brain bleed", "One pill with three blood pressure medicines after lobar haemorrhage",
                "Night-time blood pressure and the next bleed", "Nurse-led blood pressure care for people with fragile brain vessels", "How low should blood pressure go after a lobar haemorrhage?", "Blood pressure swings from visit to visit and bleeding")),
            ("Superficial siderosis", "Cortical superficial siderosis is a line of old blood on the surface of the brain", "cortical superficial siderosis on MRI", "disseminated siderosis went with more transient spells and more bleeds", (
                "Cortical superficial siderosis as a warning sign", "Disseminated siderosis and what follows in five years", "Transient spells in people with cortical siderosis", "Focal or disseminated siderosis: does the pattern matter?",
                "Convexity bleeding and later siderosis on MRI", "Siderosis that grows: repeated MRI over three years", "Reading siderosis the same way in twelve hospitals")),
            ("Microbleeds", "Lobar microbleeds are small dark dots on MRI", "the count of lobar microbleeds", "people with many lobar microbleeds had slower thinking and walking", (
                "Counting lobar microbleeds with a computer", "Lobar microbleeds and walking speed", "Microbleeds in the cerebellum: a closer look", "New microbleeds within one year of a stroke",
                "Microbleeds and thinking speed in healthy older people", "Where lobar microbleeds cluster in the brain", "Seven tesla MRI finds twice as many microbleeds")),
            ("CAA-related inflammation", "CAA-related inflammation is rare and often answers to steroids", "swelling of the white matter and relapse after steroids", "early steroids were followed by fewer relapses of the inflammation", (
                "Steroids for CAA-related inflammation", "Relapse of CAA-related inflammation after steroids stop", "White matter swelling that comes and goes", "Antibodies in spinal fluid during CAA-related inflammation",
                "Who needs a biopsy when inflammation is likely?", "Seizures as the first sign of CAA-related inflammation")),
        ],
        "chats": [
            ("Which trial has the most weight?", "**The third trial in the forest plot**, with 456 people. It has the most new bleeds, so it says the most about the average. Leaving it out does not change the direction of the result."),
            ("Write one sentence about the result for my slide.", "In eight trials, strict blood pressure control was followed by fewer new brain bleeds than usual targets. The full numbers are on the Analysis page."),
        ],
    },
    {
        "title": "Ketogenic diet for drug-resistant epilepsy in adults",
        "ask": "Does a ketogenic diet help adults with epilepsy when medicines do not work? Count the people whose seizures fell by half. Also collect country and follow-up.",
        "question": ("When does the diet count as helping?", "At least half as many seizures"),
        "against": ("What did the other group eat?", "Their usual diet"),
        "elements": {"population": "Adults with drug-resistant epilepsy", "intervention": "Ketogenic diet", "comparison": "Usual diet", "outcome": "Seizures cut by at least half"},
        "include": ["Adults with drug-resistant epilepsy", "Randomised trials"],
        "exclude": ["Children only", "No ketogenic diet", "Not a randomised trial"],
        "outcome": ("Seizures cut by half", "binary", "more"), "treatment": "ketogenic diet", "control": "usual diet", "event": "Seizures fell by at least half",
        "numbers": [(18, 52, 7, 50), (23, 71, 11, 69), (12, 40, 6, 41), (31, 94, 14, 96), (15, 48, 9, 47), (20, 63, 8, 60), (9, 34, 5, 35)],
        "topics": [
            ("Ketogenic diet", "The ketogenic diet replaces most sugar with fat, and the body then makes ketones", "seizure diaries and ketones in blood", "the ketogenic diet halved seizures in more people than the usual diet", (
                "Ketogenic diet when epilepsy medicines fail", "A modified Atkins diet for adults with focal seizures", "Staying on a ketogenic diet for a year", "Ketones in blood and the number of seizures",
                "Cooking classes for people who start a ketogenic diet", "Cholesterol during a high-fat diet for epilepsy", "Low glycaemic meals and seizure diaries")),
            ("Vagus nerve stimulation", "Vagus nerve stimulation sends small pulses through a device under the skin", "seizure counts after the stimulator was set", "vagus nerve stimulation helped more in the second year than in the first", (
                "Vagus nerve stimulation in the second year", "Faster settings for the vagus nerve stimulator", "Voice changes with vagus nerve stimulation", "Stimulation through the ear instead of an implant",
                "Replacing the battery of a vagus nerve stimulator", "Mood after vagus nerve stimulation")),
            ("Epilepsy surgery", "Epilepsy surgery can end seizures but may cost some memory", "seizures and thinking before and after epilepsy surgery", "most people were free of seizures after epilepsy surgery", (
                "Word memory after temporal lobe surgery", "Laser surgery of the hippocampus", "Waiting years before epilepsy surgery", "Driving again after temporal lobe surgery",
                "Finding the seizure focus with depth electrodes", "Free of seizures ten years after surgery", "Stopping tablets after successful surgery")),
            ("Seizure detection", "Seizure detection may warn a carer at night", "seizure detection by a wristband and by video", "seizure detection worked for most convulsions, with few wrong alarms", (
                "A wristband that detects seizures at night", "False alarms of wearable seizure detection", "Phone apps as a seizure diary", "Forecasting seizures from the heart rate",
                "Do night alarms help carers sleep?", "Bed sensors for convulsive seizures")),
        ],
        "chats": [
            ("Why is the certainty not high?", "Two parts lowered it. **Risk of bias:** people knew which diet they ate, and they counted their own seizures. **Imprecision:** only 800 people took part in all seven trials."),
            ("Which papers were left out at full text?", "Four. Three did not study a ketogenic diet, and one was not a randomised trial. The reasons are in the PRISMA diagram."),
            ("Is there a sign that small trials are missing?", "Seven trials are too few for a funnel plot test to say much. Ten is the usual minimum, so Murph leaves the test out."),
        ],
    },
    {
        "title": "Exercise and memory in early Alzheimer's disease",
        "ask": "Does supervised exercise slow memory loss in people with early Alzheimer's disease? I need the mean score, SD and number of people in each group, and the country.",
        "question": ("Which memory score?", "Any memory test of 0 to 30 points"),
        "against": ("What did the other group do?", "Usual care"),
        "elements": {"population": "People with early Alzheimer's disease", "intervention": "Supervised exercise", "comparison": "Usual care", "outcome": "Memory score"},
        "include": ["People with early Alzheimer's disease", "Randomised trials"],
        "exclude": ["Another type of dementia", "No supervised exercise", "Not a randomised trial"],
        "outcome": ("Memory score", "continuous", "more"), "treatment": "exercise", "control": "usual care", "event": "",
        "numbers": [("22.4", "3.1", 58, "21.0", "3.3", 57), ("23.1", "2.8", 74, "22.3", "2.9", 71), ("20.9", "3.6", 45, "19.2", "3.5", 46), ("21.7", "3.0", 102, "20.9", "3.2", 99), ("22.8", "2.7", 38, "21.9", "3.0", 40), ("21.2", "3.4", 66, "19.9", "3.3", 64)],
        "topics": [
            ("Supervised exercise", "Supervised exercise may keep people with early memory loss active", "a memory test after six months of supervised exercise", "supervised exercise was followed by a slightly better memory score than usual care", (
                "Supervised exercise in early Alzheimer's disease", "Walking groups and memory after six months", "Dancing twice a week for people with memory loss", "Strength training and the size of the hippocampus",
                "Tai chi and falls in early dementia", "Cycling at home with a video coach", "How much exercise is enough to help memory?")),
            ("Blood test", "A blood test for phosphorylated tau could replace a spinal tap", "phosphorylated tau in plasma and amyloid on PET", "the blood test for tau agreed with amyloid PET in nine of ten people", (
                "A blood test for tau in the memory clinic", "Phosphorylated tau in plasma against amyloid PET", "Plasma tau in people without symptoms", "Kidney disease and the blood test for tau",
                "One blood test or two? A rule for unclear results", "Telling people the result of a tau blood test")),
            ("Deep sleep", "Deep sleep may help the brain clear amyloid", "slow waves of deep sleep and amyloid on PET", "people with less deep sleep had more amyloid two years later", (
                "Deep sleep and amyloid two years later", "Sound clicks that make deep sleep stronger", "Sleep apnoea treatment and memory loss", "Napping in the afternoon and later dementia",
                "Sleep tablets in older people with memory loss", "Light therapy for restless nights in dementia")),
            ("Family carers", "Family carers do most of the daily work and often feel worn out", "the burden felt by family carers", "carers felt less burden after eight group meetings", (
                "Group meetings for family carers", "A phone line for family carers at night", "Burden and money: what family carers give up", "Respite care for one week a season",
                "Teaching carers to answer repeated questions", "Carers who are over eighty themselves")),
        ],
        "chats": [
            ("What still needs my attention?", "Murph has read all six papers. You have confirmed the values of two. **Check the other four** on the Extraction page: each value has its sentence from the paper beside it."),
            ("Can I pool different memory tests?", "Yes, with a **standardised mean difference**. If all papers used the same test, the plain mean difference is easier to explain. Here every trial used a score of 0 to 30."),
        ],
    },
    {
        "title": "Focused ultrasound for essential tremor",
        "ask": "Does focused ultrasound reduce hand tremor in people with essential tremor compared with a sham procedure? Collect the tremor score in both groups.",
        "question": ("When should the tremor be measured?", "Three months after the procedure"),
        "against": ("Which comparison?", "A sham procedure"),
        "elements": {"population": "People with essential tremor", "intervention": "Focused ultrasound of the thalamus", "comparison": "Sham procedure", "outcome": "Hand tremor score"},
        "include": ["People with essential tremor", "Randomised trials"],
        "exclude": ["Tremor from Parkinson's disease only", "No focused ultrasound", "Not a randomised trial"],
        "outcome": ("Hand tremor score", "continuous", "less"), "treatment": "focused ultrasound", "control": "sham", "event": "",
        "numbers": [("9.6", "4.2", 36, "16.1", "4.4", 34), ("10.3", "4.6", 28, "15.4", "4.1", 27), ("8.9", "3.9", 41, "16.8", "4.7", 40), ("11.2", "4.8", 25, "15.9", "4.5", 26), ("9.9", "4.1", 52, "15.7", "4.3", 50), ("10.8", "4.4", 31, "16.3", "4.6", 30), ("9.2", "4.0", 47, "16.0", "4.2", 45)],
        "topics": [
            ("Focused ultrasound", "Focused ultrasound heats a tiny spot in the thalamus without opening the skull", "hand tremor three months after focused ultrasound", "focused ultrasound lowered hand tremor more than the sham procedure", (
                "Focused ultrasound of the thalamus for hand tremor", "Focused ultrasound on the second side", "Skull density and the heat of focused ultrasound", "Tremor three years after focused ultrasound",
                "Numb fingers after focused ultrasound", "Writing and drinking after ultrasound treatment", "Who is a good candidate for focused ultrasound?")),
            ("Deep brain stimulation", "Deep brain stimulation needs thin leads in the brain and a battery in the chest", "tremor with the deep brain leads on and off", "deep brain stimulation kept its benefit, though settings had to be raised", (
                "Deep brain stimulation after ten years", "Leads that steer the current in deep brain stimulation", "Slurred speech with deep brain leads on both sides", "Stimulation only when the tremor starts",
                "Asleep or awake during deep brain surgery", "Batteries that charge through the skin")),
            ("Propranolol", "Propranolol is an old tablet that calms tremor in about half of the people", "tremor on propranolol and side effects", "half of the people had less tremor on propranolol, and one in five stopped it", (
                "Propranolol or primidone as the first tablet", "Why people stop propranolol", "A long-acting propranolol capsule", "Propranolol before a speech or a concert",
                "Asthma and tablets for tremor", "Small doses of primidone at night")),
            ("Tremor sensors", "Tremor sensors in a watch can measure shaking all day", "tremor sensors in a watch during daily life", "the watch agreed well with the neurologist's score", (
                "Tremor sensors in a watch worn for a month", "Spiral drawings scored by a computer", "A phone in the hand as a tremor sensor", "Telling essential tremor from Parkinson's with a sensor",
                "A spoon that steadies the hand", "Tremor through the day: morning, coffee and evening")),
        ],
        "chats": [
            ("Why did you suggest to exclude the watch studies?", "They measure tremor, but nobody is treated with focused ultrasound in them, so they fit your reason **“No focused ultrasound”**. You can still change each one before you confirm."),
        ],
    },
]
