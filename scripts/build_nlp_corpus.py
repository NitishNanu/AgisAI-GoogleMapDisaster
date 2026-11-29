"""
AegisAI / RescueNet AI — NLP Disaster Corpus Generation and Pipeline Training.

Generates 2,700+ diverse synthetic disaster reports across 9 emergency classes:
- FLOOD, FIRE, EARTHQUAKE, LANDSLIDE, CYCLONE, BUILDING_COLLAPSE, ROAD_ACCIDENT, INDUSTRIAL_ACCIDENT, OTHER
Includes:
- Template group IDs for strict leak-free train/test splitting (GroupShuffleSplit).
- Indian English/Hinglish idioms, local landmarks, typo injection, urgency prefixes.
- 100+ hand-written realistic, non-template holdout sentences.
- Evaluates held-out F1, realistic holdout F1, calibration, and news-feed thresholding.
- Serializes trained Pipeline (TF-IDF + LogisticRegression) to joblib artifact and metadata JSON.
"""

import json
import os
import random
from pathlib import Path
import numpy as np
import joblib
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline
from sklearn.metrics import classification_report, accuracy_score, brier_score_loss, confusion_matrix
from sklearn.model_selection import GroupShuffleSplit

DISASTER_CLASSES = [
    "FLOOD",
    "FIRE",
    "EARTHQUAKE",
    "LANDSLIDE",
    "CYCLONE",
    "BUILDING_COLLAPSE",
    "ROAD_ACCIDENT",
    "INDUSTRIAL_ACCIDENT",
    "OTHER",
]

LOCATIONS = [
    "Sector 17 downtown", "North Industrial Zone", "Riverside Parkway", "Main Highway 44",
    "Hillside Pass", "Coastal Harbor Bay", "Central Commercial Square", "East Suburb District",
    "Metro Rail Station", "Highway Expressway Mile 22", "Old City Market", "Residential Sector 9",
    "Valley Ridge Road", "Port Terminal 4", "University Campus Perimeter", "Southern Boulevard",
    "Andheri Subway Mumbai", "Dadar TT Circle", "Connaught Place Ring Road", "Electronic City Phase 1",
    "Salt Lake Sector 5", "MG Road Junction", "Koramangala 4th Block", "Hinjewadi IT Park Phase 2",
    "Rohini Sector 11", "Velachery Main Road Chennai", "Banjara Hills Road 12", "Lonavala Ghat Pass",
    "Majerhat Bridge Area", "Outer Ring Road Marathahalli", "GT Karnal Road Bypass",
]

SEVERITY_MODIFIERS = [
    "critical", "severe", "massive", "catastrophic", "heavy", "intense",
    "rapidly spreading", "major", "life-threatening", "emergency level 3",
    "bahut zyada", "bhayanak", "uncontrollable", "extreme",
]

URGENCY_PREFIXES = [
    "URGENT: ", "SOS ALERT: ", "DISPATCH CALL: ", "CITIZEN REPORT: ", "POLICE WIRE: ",
    "EMERGENCY 112: ", "CONTROL ROOM UPDATE: ", "ATTN NDRF: ", "BREAKING: ", "", "", "",
]

TYPO_MAP = {
    "water": ["watr", "wtr"],
    "flood": ["flod", "floood"],
    "emergency": ["emrgncy", "emergancy"],
    "building": ["bulding", "bldg"],
    "collapse": ["colapse", "collaps"],
    "accident": ["accidnt", "axident"],
    "hospital": ["hosptal", "hsptl"],
    "trapped": ["trappd", "trappedd"],
    "smoke": ["smok", "smooke"],
    "cyclone": ["cylone", "cyclon"],
    "highway": ["hwy", "highwy"],
}

def inject_typos(text: str, rng: random.Random, p: float = 0.15) -> str:
    words = text.split()
    new_words = []
    for w in words:
        w_lower = w.lower().strip(".,!?:")
        if w_lower in TYPO_MAP and rng.random() < p:
            rep = rng.choice(TYPO_MAP[w_lower])
            new_words.append(rep)
        else:
            new_words.append(w)
    return " ".join(new_words)

# 15 distinct template structures per class = 135 templates
CLASS_TEMPLATES = {
    "FLOOD": [
        ("FLOOD_T01", "Heavy rainfall causing {sev} waterlogging and submerged roadways near {loc}."),
        ("FLOOD_T02", "River broke its embankments flooding houses and submerging cars in {loc}."),
        ("FLOOD_T03", "Flash flood warning issued as flood waters rise 4 feet along {loc}."),
        ("FLOOD_T04", "Water levels rising rapidly in residential neighborhood at {loc}, rescue boats deployed."),
        ("FLOOD_T05", "Storm drain overflow causing inundated streets and stranded motorists at {loc}."),
        ("FLOOD_T06", "Torrential downpour inundated basements and ground floors in {loc}."),
        ("FLOOD_T07", "Dam spillway overflow inundating agricultural fields and suburban roads near {loc}."),
        ("FLOOD_T08", "Severe water accumulation blocking main transit lines and underpasses at {loc}."),
        ("FLOOD_T09", "Rapid surge of muddy flood water trapping residents on rooftops in {loc}."),
        ("FLOOD_T10", "Creek overflow caused widespread flooding across lower {loc}, evacuation in progress."),
        ("FLOOD_T11", "Paani bhar gaya road pe poora flooded near {loc}, vehicles drowning."),
        ("FLOOD_T12", "Nullah overflowed after continuous heavy rain, dirty flood water inside houses at {loc}."),
        ("FLOOD_T13", "Water logging up to 5 feet under {loc} bridge, bus stuck in water."),
        ("FLOOD_T14", "Subway completely filled with rainwater at {loc}, rescue teams using rafts."),
        ("FLOOD_T15", "Lake breach reported near {loc}, low-lying basti flooded emergency help needed."),
    ],
    "FIRE": [
        ("FIRE_T01", "Massive structural blaze engulfing 3-story commercial complex near {loc}."),
        ("FIRE_T02", "Wildfire ignited by lightning spreading fast through timber trees toward {loc}."),
        ("FIRE_T03", "Thick black smoke and intense flames erupting from warehouse roof at {loc}."),
        ("FIRE_T04", "Residential apartment building on fire, multiple fire tenders dispatched to {loc}."),
        ("FIRE_T05", "Scrap yard fire producing toxic fumes and expanding rapidly near {loc}."),
        ("FIRE_T06", "Brush fire threatening residential subdivisions along {loc}."),
        ("FIRE_T07", "Commercial kitchen cylinder fire spreading through ventilation ducts in {loc}."),
        ("FIRE_T08", "Electrical short circuit inside transformer substation creating heavy sparks and blaze in {loc}."),
        ("FIRE_T09", "Inferno reported in multi-unit storage facility with chemical drums near {loc}."),
        ("FIRE_T10", "Forest fire crown burning moving rapidly with wind gusts approaching {loc}."),
        ("FIRE_T11", "Badi aag lagi hai godown me at {loc}, smoke everywhere people screaming."),
        ("FIRE_T12", "Garment factory catch fire on third floor at {loc}, fire brigade arriving."),
        ("FIRE_T13", "Massive blaze in slum settlement jhuggis near {loc}, LPG cylinders bursting."),
        ("FIRE_T14", "Hospital basement caught fire due to generator explosion near {loc}, evacuating ICU."),
        ("FIRE_T15", "Flames leaping from rooftop restaurant at {loc}, people trapped on terrace."),
    ],
    "EARTHQUAKE": [
        ("EARTHQUAKE_T01", "Magnitude 6.2 seismic tremor felt violently across city, centered near {loc}."),
        ("EARTHQUAKE_T02", "Violent ground shaking cracked concrete pavements and shattered storefronts at {loc}."),
        ("EARTHQUAKE_T03", "Earthquake aftershock caused structural tremors and falling masonry in {loc}."),
        ("EARTHQUAKE_T04", "Seismic event knocked out electrical substations and fractured road bridges near {loc}."),
        ("EARTHQUAKE_T05", "Strong earthquake tremor triggered widespread panic and building fissures in {loc}."),
        ("EARTHQUAKE_T06", "Surface faulting and cracked building foundations reported across {loc}."),
        ("EARTHQUAKE_T07", "Severe tremor recorded at 10km depth, swaying high-rise towers in {loc}."),
        ("EARTHQUAKE_T08", "Subterranean shock caused broken gas mains and structural cracking in {loc}."),
        ("EARTHQUAKE_T09", "Moderate foreshock followed by 5.8 magnitude tremor felt across {loc}."),
        ("EARTHQUAKE_T10", "Seismological bureau alerts public to ongoing aftershocks rattling {loc}."),
        ("EARTHQUAKE_T11", "Bhookamp ke jhatke intense earthquake felt in {loc}, fans shaking violently."),
        ("EARTHQUAKE_T12", "Ground was shaking for 30 seconds at {loc}, people ran out on streets in panic."),
        ("EARTHQUAKE_T13", "Cracks appeared on walls of multi-story flats after strong tremor near {loc}."),
        ("EARTHQUAKE_T14", "Epicenter reported 35km from {loc}, heavy tremors felt across district."),
        ("EARTHQUAKE_T15", "Ceiling plaster fell and windows broke during sudden seismic quake at {loc}."),
    ],
    "LANDSLIDE": [
        ("LANDSLIDE_T01", "Massive mudslide and boulder fall completely blocked highway passage at {loc}."),
        ("LANDSLIDE_T02", "Heavy rains triggered hillside slope failure burying two vehicles in {loc}."),
        ("LANDSLIDE_T03", "Unstable cliff collapse washed earth and rocks across mountain switchback near {loc}."),
        ("LANDSLIDE_T04", "Debris flow containing boulders and mud surging into valley road at {loc}."),
        ("LANDSLIDE_T05", "Erosion slope collapse severed retaining wall and blocked traffic near {loc}."),
        ("LANDSLIDE_T06", "Steep embankment gave way after 48 hours of rain, threatening homes at {loc}."),
        ("LANDSLIDE_T07", "Rock avalanche crashing down gorge, cutting off vehicle transit to {loc}."),
        ("LANDSLIDE_T08", "Saturated mountain slope collapsed, engulfing road shoulder near {loc}."),
        ("LANDSLIDE_T09", "Earth slip and fractured soil shifting downward onto residential road in {loc}."),
        ("LANDSLIDE_T10", "Mudflow swept away telephone poles and obstructed primary route to {loc}."),
        ("LANDSLIDE_T11", "Pahad se mitti aur patthar gir gaye at {loc}, landslide blocked entire ghat road."),
        ("LANDSLIDE_T12", "Major land slip in hilly section near {loc}, vehicles stranded both sides."),
        ("LANDSLIDE_T13", "Heavy boulder fell from hill on passing bus near {loc}, road completely shut."),
        ("LANDSLIDE_T14", "Hill slope washed away by mud torrent near {loc}, retaining wall broken."),
        ("LANDSLIDE_T15", "Soil erosion causing ground displacement and rockslide danger on route to {loc}."),
    ],
    "CYCLONE": [
        ("CYCLONE_T01", "Category 3 cyclone making landfall with 140 km/h wind gusts approaching {loc}."),
        ("CYCLONE_T02", "Violent hurricane winds tearing off metal roofs and uprooting trees in {loc}."),
        ("CYCLONE_T03", "Severe gale storm surge flooding coastal seawalls and pier front at {loc}."),
        ("CYCLONE_T04", "Tropical cyclone warning issued, extreme barometric drop recorded near {loc}."),
        ("CYCLONE_T05", "Typhoon eyewall passing over coastline, bringing destructive wind shear to {loc}."),
        ("CYCLONE_T06", "Blinding squall line and hurricane-force gusts knocking down billboards in {loc}."),
        ("CYCLONE_T07", "Severe coastal tempest causing high waves and destructive winds across {loc}."),
        ("CYCLONE_T08", "Cyclone eyewall debris blowing dangerously down empty streets of {loc}."),
        ("CYCLONE_T09", "High-velocity ocean windstorm tearing down electrical towers near {loc}."),
        ("CYCLONE_T10", "Deep depression intensified into severe cyclonic storm approaching {loc}."),
        ("CYCLONE_T11", "Toofan aa gaya violent storm winds blowing away tin shed roofs at {loc}."),
        ("CYCLONE_T12", "Coastal cyclone alert, sea water entering fishing villages near {loc}."),
        ("CYCLONE_T13", "Squall and stormy cyclone wind with 110kmph speed uprooting electric poles at {loc}."),
        ("CYCLONE_T14", "Super cyclonic storm warning issued for coastal belt near {loc}, mandatory evacuation."),
        ("CYCLONE_T15", "Fierce gale force storm blowing debris and shattering glass windows at {loc}."),
    ],
    "BUILDING_COLLAPSE": [
        ("BUILDING_COLLAPSE_T01", "Four-story residential building suffered sudden structural collapse in {loc}."),
        ("BUILDING_COLLAPSE_T02", "Commercial roof caved in under heavy load, trapping workers inside {loc}."),
        ("BUILDING_COLLAPSE_T03", "Old brick masonry structure suffered sudden facade failure and debris crush at {loc}."),
        ("BUILDING_COLLAPSE_T04", "Demolition failure caused unintended pancake collapse of warehouse in {loc}."),
        ("BUILDING_COLLAPSE_T05", "Excavation failure caused adjacent residential foundation to collapse in {loc}."),
        ("BUILDING_COLLAPSE_T06", "Balcony and stairwell detachment in multi-family dwelling at {loc}."),
        ("BUILDING_COLLAPSE_T07", "Ceiling support beam fractured causing floor slab collapse in {loc}."),
        ("BUILDING_COLLAPSE_T08", "Search and rescue teams deploying acoustic sensors to collapsed structure in {loc}."),
        ("BUILDING_COLLAPSE_T09", "Industrial silo structure failed and collapsed onto adjacent office in {loc}."),
        ("BUILDING_COLLAPSE_T10", "Structural columns buckled causing progressive failure of floor plates in {loc}."),
        ("BUILDING_COLLAPSE_T11", "Purani building gir gayi at {loc}, many families buried under debris rubble."),
        ("BUILDING_COLLAPSE_T12", "Under-construction flyover pillar beam collapsed on road at {loc}."),
        ("BUILDING_COLLAPSE_T13", "Multi-storey chawl wall collapse in {loc}, NDRF cutting through concrete slabs."),
        ("BUILDING_COLLAPSE_T14", "House roof gave way suddenly crushing sleeping occupants at {loc}."),
        ("BUILDING_COLLAPSE_T15", "Commercial arcade ceiling caved in trapping shoppers under wreckage at {loc}."),
    ],
    "ROAD_ACCIDENT": [
        ("ROAD_ACCIDENT_T01", "Multi-car pileup involving 8 passenger vehicles and freight truck on {loc}."),
        ("ROAD_ACCIDENT_T02", "Overturned tanker truck blocking both lanes of expressway near {loc}."),
        ("ROAD_ACCIDENT_T03", "Head-on collision between commuter bus and utility van along {loc}."),
        ("ROAD_ACCIDENT_T04", "High-speed rollover crash resulting in vehicle ejection on {loc}."),
        ("ROAD_ACCIDENT_T05", "Delivery van collided with highway guardrail, blocking traffic at {loc}."),
        ("ROAD_ACCIDENT_T06", "Chain reaction vehicle collision during foggy morning commute on {loc}."),
        ("ROAD_ACCIDENT_T07", "Motorcycle collision with box truck requiring immediate medevac at {loc}."),
        ("ROAD_ACCIDENT_T08", "T-bone crash at major traffic intersection causing severe vehicle damage at {loc}."),
        ("ROAD_ACCIDENT_T09", "Cargo trailer jackknifed across 3 highway lanes causing gridlock near {loc}."),
        ("ROAD_ACCIDENT_T10", "Sedan struck concrete divider at high speed causing vehicle intrusion on {loc}."),
        ("ROAD_ACCIDENT_T11", "Gaadi ka bhayanak accident collision between dumper and car at {loc}."),
        ("ROAD_ACCIDENT_T12", "State transport bus overturned on sharp turn near {loc}, passengers injured."),
        ("ROAD_ACCIDENT_T13", "Speeding SUV rammed into auto rickshaw at {loc} signal, ambulance needed."),
        ("ROAD_ACCIDENT_T14", "Truck brake failure caused crash into four cars at toll plaza near {loc}."),
        ("ROAD_ACCIDENT_T15", "Hit and run collision on flyover at {loc}, victim unconscious on road."),
    ],
    "INDUSTRIAL_ACCIDENT": [
        ("INDUSTRIAL_ACCIDENT_T01", "High-pressure ammonia pipeline rupture at refrigeration warehouse in {loc}."),
        ("INDUSTRIAL_ACCIDENT_T02", "Chemical vat explosion releasing dense acidic gas vapor cloud over {loc}."),
        ("INDUSTRIAL_ACCIDENT_T03", "Toxic solvent spill from freight tanker threatening municipal drains at {loc}."),
        ("INDUSTRIAL_ACCIDENT_T04", "Boiler explosion inside textile manufacturing facility in {loc}."),
        ("INDUSTRIAL_ACCIDENT_T05", "Hazardous chlorine gas leak detected at water treatment facility near {loc}."),
        ("INDUSTRIAL_ACCIDENT_T06", "Petrochemical storage tank fire with risk of BLEVE explosion at {loc}."),
        ("INDUSTRIAL_ACCIDENT_T07", "Pressurized steam valve blowout causing flash burns to operators at {loc}."),
        ("INDUSTRIAL_ACCIDENT_T08", "Combustible dust explosion inside grain processing elevator near {loc}."),
        ("INDUSTRIAL_ACCIDENT_T09", "Acid drum breach during forklift transit spilling corrosive liquid at {loc}."),
        ("INDUSTRIAL_ACCIDENT_T10", "Smelting furnace failure causing molten metal spill inside foundry in {loc}."),
        ("INDUSTRIAL_ACCIDENT_T11", "Chemical factory gas leak gas ris raha hai near {loc}, workers choking."),
        ("INDUSTRIAL_ACCIDENT_T12", "Reactor vessel burst in pharmaceutical unit at {loc}, toxic acid spill."),
        ("INDUSTRIAL_ACCIDENT_T13", "Industrial boiler blast in MIDC area at {loc}, factory shed blown off."),
        ("INDUSTRIAL_ACCIDENT_T14", "Poisonous fumes leaking from chemical tanker at {loc}, hazmat alert."),
        ("INDUSTRIAL_ACCIDENT_T15", "Transformer oil explosion inside industrial manufacturing unit at {loc}."),
    ],
    "OTHER": [
        ("OTHER_T01", "Routine city maintenance and scheduled streetlight repair in {loc}."),
        ("OTHER_T02", "Lost golden retriever dog spotted wandering near playground in {loc}."),
        ("OTHER_T03", "Citizen inquiry regarding weekly municipal trash collection schedule in {loc}."),
        ("OTHER_T04", "Minor civic noise complaint about loud music from park event in {loc}."),
        ("OTHER_T05", "Scheduled power outage for transformer upgrades in {loc}."),
        ("OTHER_T06", "Pothole patching crew working on secondary road near {loc}."),
        ("OTHER_T07", "Water main scheduled inspection with low pressure alert in {loc}."),
        ("OTHER_T08", "Permit request for neighborhood block party festival in {loc}."),
        ("OTHER_T09", "Information request on property tax assessment office hours in {loc}."),
        ("OTHER_T10", "Traffic signal timing adjustment being conducted at junction in {loc}."),
        ("OTHER_T11", "Municipality cleaning garbage pile and clearing drain near {loc}."),
        ("OTHER_T12", "Small stray cattle sitting on road divider causing slow traffic at {loc}."),
        ("OTHER_T13", "Tree branch trimming by municipal garden dept scheduled tomorrow in {loc}."),
        ("OTHER_T14", "Water supply pipeline repair work notice for residents in {loc}."),
        ("OTHER_T15", "Lost wallet and voter id card reported at police chowki near {loc}."),
    ],
}

# 108 realistic hand-written non-template sentences (12 per class)
REALISTIC_HOLDOUT_SAMPLES = [
    # FLOOD
    ("Water is up to my chest in Andheri subway please send rescue boat quickly my mother is with me", "FLOOD"),
    ("Mithi river overflowed completely all ground floor tenements in Kranti Nagar under 4ft muddy water", "FLOOD"),
    ("Continuous cloudburst since 3am, Dadar circle looking like a swimming pool, all cars submerged", "FLOOD"),
    ("We are stuck on roof of our house in Sangli basti, flood current is very fast please hurry", "FLOOD"),
    ("Heavy waterlogging on Western Express Highway near domestic airport, traffic completely halted", "FLOOD"),
    ("Canal breach in village near canal bund, paddy fields and 50 houses submerged overnight", "FLOOD"),
    ("Basement parking flooded up to ceiling in highrise apartment, emergency pumps failing", "FLOOD"),
    ("School bus surrounded by flash flood water on low causeway bridge, 20 children waiting inside", "FLOOD"),
    ("Drainage backflow caused dirty sewage water to flood entire residential colony ground floors", "FLOOD"),
    ("Rainwater entered electrical substation near river bank, power cut off due to water inundation", "FLOOD"),
    ("Nullah overflowing into slums near railway tracks, people moving their belongings on cots", "FLOOD"),
    ("Severe flash flood gushing through narrow mountain town main bazaar washing away parked scooters", "FLOOD"),

    # FIRE
    ("Massive smoke billowing from chemical godown in Bhiwandi, loud thuds of drums bursting", "FIRE"),
    ("Apartment on 14th floor caught fire due to AC compressor blast, flames visible from balcony", "FIRE"),
    ("Fire in slum cluster near Bandra station, dry bamboo huts catching fire in seconds", "FIRE"),
    ("Hospital ICU caught fire due to short circuit, doctors trying to evacuate patients on stretchers", "FIRE"),
    ("Forest fire spreading along hill slopes near residential colony, wind blowing embers into gardens", "FIRE"),
    ("Coaching center on second floor on fire, students jumping on mattresses below to escape", "FIRE"),
    ("Dense black smoke from tire godown fire suffocating whole neighborhood, fire brigade on scene", "FIRE"),
    ("Fire broke out in shopping mall food court kitchen, fire alarms ringing and people rushing down stairs", "FIRE"),
    ("LPG cylinder delivery truck caught fire, 5 cylinders have already exploded with fireball", "FIRE"),
    ("Plastic manufacturing godown fully engulfed in raging flames, fire tenders struggling with water shortage", "FIRE"),
    ("Short circuit in cloth market basement shop, dense toxic fumes trapped in narrow galli", "FIRE"),
    ("Dry grass and bush fire near highway fuel station, petrol pump staff spraying foam", "FIRE"),

    # EARTHQUAKE
    ("Everything was shaking violently for 20 seconds, ceiling fan swinging and wall mirrors cracked", "EARTHQUAKE"),
    ("Strong earthquake tremor felt across Delhi NCR, everyone ran down stairs from highrise apartments", "EARTHQUAKE"),
    ("Old school building cracked down the middle during magnitude 5.8 tremor, students evacuated to ground", "EARTHQUAKE"),
    ("Massive aftershock jolted the town at midnight, people sleeping on streets out of fear", "EARTHQUAKE"),
    ("Earthquake tremor caused fissures on village road and water pipe burst underground", "EARTHQUAKE"),
    ("Epicenter near Uttarkashi, tremors shook hills, plaster falling from ceilings in district hospital", "EARTHQUAKE"),
    ("Rattling sound like freight train before violent horizontal tremor shook all furniture off walls", "EARTHQUAKE"),
    ("Felt 3 tremors within 2 hours, cracks opened in ceiling beams of our 50-year-old apartment building", "EARTHQUAKE"),
    ("Ground shook so violently that standing up was impossible, temple shikhara tilted dangerously", "EARTHQUAKE"),
    ("Seismic shocks registered at magnitude 6.4, bridge spans separated by several inches", "EARTHQUAKE"),
    ("Tremors felt while driving car, felt like tires were punctured before realizing it was an earthquake", "EARTHQUAKE"),
    ("Earthquake caused boundary walls of several bungalows to collapse into adjacent alleys", "EARTHQUAKE"),

    # LANDSLIDE
    ("Huge boulder fell on Mumbai-Pune expressway near Khandala, traffic backed up for 10 kilometers", "LANDSLIDE"),
    ("Entire hillside gave way after cloudburst, mud and trees buried 3 houses in hill village", "LANDSLIDE"),
    ("Road to Kedarnath blocked by rockslide at jungle chatti, 500 pilgrims stranded on road", "LANDSLIDE"),
    ("Mudflow and slush poured into tea estate staff quarters from mountain slope above", "LANDSLIDE"),
    ("Retaining wall along ghat road collapsed into valley, carrying half the asphalt road with it", "LANDSLIDE"),
    ("Continuous rain triggered mud avalanche that swept passenger jeep down into steep gorge", "LANDSLIDE"),
    ("Hillock collapsed on railway tracks between two tunnels, passenger train stopped just in time", "LANDSLIDE"),
    ("Loose shale and gravel falling continuously across hairpin bend, vehicle wheels getting stuck", "LANDSLIDE"),
    ("Massive landslide wiped out 200 meters of national highway, restoration will take at least 3 days", "LANDSLIDE"),
    ("Earth slip behind resort crushed swimming pool and dining hall, tourists evacuating on foot", "LANDSLIDE"),
    ("Saturated soil slope slid down on hillside road, debris piled 10 feet high across both lanes", "LANDSLIDE"),
    ("Rockfall alert issued on mountain highway, heavy boulders crashed onto parked cargo truck", "LANDSLIDE"),

    # CYCLONE
    ("Cyclone Biparjoy making landfall, winds howling at 120kmph and tin roofs flying through air", "CYCLONE"),
    ("High sea waves breached marina promenade, seawater entering coastal cottages and roads", "CYCLONE"),
    ("Uprooted banyan trees lying across major roads after night of torrential cyclonic gales", "CYCLONE"),
    ("Extreme barometric drop, coastal fishing boats overturned in harbor by violent storm surge", "CYCLONE"),
    ("Electricity pylons bent like matchsticks in coastal delta due to fierce cyclone gusting", "CYCLONE"),
    ("Tin shed from warehouse blew away and smashed into residential colony parking lot", "CYCLONE"),
    ("Coastal storm surge has reached 3 meters above normal tide, sea water inside beach resorts", "CYCLONE"),
    ("Gale force winds shattered glass facades of IT park towers, roads littered with glass shards", "CYCLONE"),
    ("Red alert for severe cyclonic storm approaching coast, mandatory evacuation of fishermen settlements", "CYCLONE"),
    ("Horizontal blinding rain with 130 kmph gusts, impossible to stand outside, mobile towers down", "CYCLONE"),
    ("Severe tropical storm knocked down coconut trees onto power lines plunging district into darkness", "CYCLONE"),
    ("Sea wall gave away under cyclonic tidal pounding, saltwater flooding village streets", "CYCLONE"),

    # BUILDING_COLLAPSE
    ("Four storey chawl collapsed in Dongri, 25 people suspected trapped under concrete wreckage", "BUILDING_COLLAPSE"),
    ("Under-construction flyover segment dropped onto moving traffic below, crane deployed", "BUILDING_COLLAPSE"),
    ("Roof of 60-year-old textile mill canteen caved in during lunch hour, workers injured", "BUILDING_COLLAPSE"),
    ("Foundation excavation on adjacent plot caused three-story apartment to tilt and collapse", "BUILDING_COLLAPSE"),
    ("Balcony of second floor collapsed onto vegetable vendors on street below", "BUILDING_COLLAPSE"),
    ("Multi-deck parking slab pancaked onto lower level, crushing 15 cars and two attendants", "BUILDING_COLLAPSE"),
    ("Ceiling of government hospital ward fell on patient beds, staff rushing with stretchers", "BUILDING_COLLAPSE"),
    ("Old dilapidated building in walled city gave way after heavy rain, rescue workers digging by hand", "BUILDING_COLLAPSE"),
    ("Concrete lintel beam cracked and staircase detached from apartment building, residents trapped on upper floors", "BUILDING_COLLAPSE"),
    ("Grain storage warehouse structure collapsed under weight of stacked bags, workers buried", "BUILDING_COLLAPSE"),
    ("Facade masonry and parapet wall collapsed onto busy market footpath crushing three stalls", "BUILDING_COLLAPSE"),
    ("Basement pillar buckled during illegal remodeling, entire residential tower evacuated urgently", "BUILDING_COLLAPSE"),

    # ROAD_ACCIDENT
    ("Multi vehicle pileup on expressway in thick morning fog, 12 cars smashed into each other", "ROAD_ACCIDENT"),
    ("State transport luxury bus overturned into roadside ditch on sharp turn, 30 injured", "ROAD_ACCIDENT"),
    ("Oil tanker truck overturned on bridge spilling furnace oil, roadway slick and two-wheelers skidding", "ROAD_ACCIDENT"),
    ("Speeding truck broke through median barrier and collided head on with passenger tempo", "ROAD_ACCIDENT"),
    ("Motorcycle rider thrown 20 feet after colliding with dumper truck at traffic signal, unconscious", "ROAD_ACCIDENT"),
    ("Auto rickshaw crushed between two private buses at red light, passengers need immediate ambulance", "ROAD_ACCIDENT"),
    ("Cargo container detached from trailer on flyover and landed on small hatchback car below", "ROAD_ACCIDENT"),
    ("Sedan car hit concrete road divider at 100kmph, engine compartment in flames, driver extracted", "ROAD_ACCIDENT"),
    ("School van collided with tractor trolley on rural road, villagers helping injured kids", "ROAD_ACCIDENT"),
    ("Drunk driver rammed SUV into night pavement dwellers, police and ambulance dispatched", "ROAD_ACCIDENT"),
    ("Delivery boy bike slipped on diesel spill and hit by following truck on ring road flyover", "ROAD_ACCIDENT"),
    ("Highway bus rear ended stationary breakdown truck on shoulder, front cabin completely crumpled", "ROAD_ACCIDENT"),

    # INDUSTRIAL_ACCIDENT
    ("Ammonia gas leak from ice cold storage factory in MIDC, residents coughing and eyes burning", "INDUSTRIAL_ACCIDENT"),
    ("Boiler exploded in chemical dye manufacturing unit, blast heard 3km away, fire spreading", "INDUSTRIAL_ACCIDENT"),
    ("Chlorine gas valve leakage at municipal water treatment plant, operators fainting", "INDUSTRIAL_ACCIDENT"),
    ("Molten metal splashed from induction furnace at steel rolling mill, 4 foundry workers burned", "INDUSTRIAL_ACCIDENT"),
    ("Toxic solvent tanker burst valve while unloading at pharmaceutical facility, hazmat team required", "INDUSTRIAL_ACCIDENT"),
    ("Chemical reactor vessel overpressurized and exploded, blowing roof off synthesis lab", "INDUSTRIAL_ACCIDENT"),
    ("Dense orange nitric acid fumes leaking from storage tank near railway freight siding", "INDUSTRIAL_ACCIDENT"),
    ("Underground high pressure LPG pipeline rupture near refinery perimeter wall, siren sounding", "INDUSTRIAL_ACCIDENT"),
    ("Grain elevator dust explosion blew out side panels of storage silo, workers trapped on gantry", "INDUSTRIAL_ACCIDENT"),
    ("Acid spill from broken storage vat eating through factory floor and releasing choking vapors", "INDUSTRIAL_ACCIDENT"),
    ("Sulfur dioxide leak detected in fertilizer plant compound, plant emergency lockdown initiated", "INDUSTRIAL_ACCIDENT"),
    ("Electrical flashover in high voltage capacitor bank caused fire and arc blast injuries in substation", "INDUSTRIAL_ACCIDENT"),

    # OTHER
    ("Municipal corporation notice: water supply will be shut off tomorrow for valve replacement", "OTHER"),
    ("Lost black labrador retriever dog with red collar near sector 4 community center", "OTHER"),
    ("Loud wedding procession with DJ music blocking colony lane, please send beat constable", "OTHER"),
    ("Pothole on main market street has become very deep, please ask road department to patch it", "OTHER"),
    ("Garbage truck has not visited our street for three days, garbage bin overflowing on pavement", "OTHER"),
    ("Scheduled power cut from 10am to 4pm for tree trimming near overhead electrical cables", "OTHER"),
    ("Streetlight not working on lane 5 for two weeks, area is very dark at night", "OTHER"),
    ("Found lost set of two-wheeler keys near jogging track park bench, deposited at guard booth", "OTHER"),
    ("Inquiry regarding opening hours of Aadhaar card enrollment center at collector office", "OTHER"),
    ("Stray cattle herd sitting in middle of junction causing minor vehicular slowdown", "OTHER"),
    ("Tree branch fell on empty parked car causing minor dent on roof, no injuries reported", "OTHER"),
    ("Application status inquiry for residential building construction trade license renewal", "OTHER"),
]

def generate_corpus(samples_per_class: int = 320, seed: int = 42):
    """
    Generates 2,880+ samples (>= 320 per class across 9 classes).
    Each sample has unique ID, text, label, and template_id.
    """
    rng = random.Random(seed)
    samples = []
    sample_id = 1

    for cls_name, tlist in CLASS_TEMPLATES.items():
        class_samples = []
        # Cycle through templates to ensure even distribution across template IDs
        while len(class_samples) < samples_per_class:
            for tpl_id, tpl_text in tlist:
                loc = rng.choice(LOCATIONS)
                sev = rng.choice(SEVERITY_MODIFIERS)
                prefix = rng.choice(URGENCY_PREFIXES)
                sentence = tpl_text.format(loc=loc, sev=sev)
                raw_text = f"{prefix}{sentence}".strip()
                # Apply subtle typo injection
                final_text = inject_typos(raw_text, rng, p=0.12)

                class_samples.append({
                    "id": f"SMP_{sample_id:05d}",
                    "text": final_text,
                    "label": cls_name,
                    "template_id": tpl_id,
                    "is_synthetic": True,
                })
                sample_id += 1
                if len(class_samples) >= samples_per_class:
                    break
        samples.extend(class_samples)

    rng.shuffle(samples)
    return samples

def build_and_train():
    print("=" * 70)
    print("AEGIS-AI NLP CORPUS GENERATION AND PIPELINE TRAINING")
    print("=" * 70)

    # 1. Paths
    nlp_dir = Path(__file__).resolve().parent.parent / "backend" / "app" / "modules" / "ai" / "nlp"
    data_dir = nlp_dir / "data"
    models_dir = nlp_dir / "models"
    data_dir.mkdir(parents=True, exist_ok=True)
    models_dir.mkdir(parents=True, exist_ok=True)

    # 2. Generate corpus & save JSON
    corpus = generate_corpus(samples_per_class=320, seed=42)
    corpus_file = data_dir / "disaster_nlp_corpus.json"
    with open(corpus_file, "w", encoding="utf-8") as f:
        json.dump(corpus, f, indent=2)
    print(f"[1/6] Generated {len(corpus)} samples across {len(DISASTER_CLASSES)} classes.")
    print(f"      Saved corpus to: {corpus_file}")

    # 3. Save realistic holdout JSON
    realistic_data = [
        {"id": f"REAL_{idx+1:03d}", "text": text, "label": label, "is_synthetic": False}
        for idx, (text, label) in enumerate(REALISTIC_HOLDOUT_SAMPLES)
    ]
    realistic_file = data_dir / "realistic_holdout.json"
    with open(realistic_file, "w", encoding="utf-8") as f:
        json.dump(realistic_data, f, indent=2)
    print(f"[2/6] Saved {len(realistic_data)} realistic non-template holdout samples to: {realistic_file}")

    # 4. Leak-Free Train / Test Split using GroupShuffleSplit on template_id
    texts = [s["text"] for s in corpus]
    labels = [s["label"] for s in corpus]
    groups = [s["template_id"] for s in corpus]

    gss = GroupShuffleSplit(n_splits=1, train_size=0.80, random_state=42)
    train_idx, test_idx = next(gss.split(texts, labels, groups=groups))

    X_train = [texts[i] for i in train_idx]
    y_train = [labels[i] for i in train_idx]
    X_test = [texts[i] for i in test_idx]
    y_test = [labels[i] for i in test_idx]
    test_groups = set([groups[i] for i in test_idx])
    train_groups = set([groups[i] for i in train_idx])

    print(f"[3/6] Split by template_id (GroupShuffleSplit 80/20):")
    print(f"      Train samples: {len(X_train)} ({len(train_groups)} templates)")
    print(f"      Test samples:  {len(X_test)} ({len(test_groups)} templates)")
    print(f"      Overlap templates: {train_groups.intersection(test_groups)} (zero leakage)")

    # 5. Train Pipeline
    pipeline = Pipeline([
        ("tfidf", TfidfVectorizer(
            ngram_range=(1, 2),
            max_features=6000,
            sublinear_tf=True,
            stop_words="english",
        )),
        ("clf", LogisticRegression(
            C=3.0,
            class_weight="balanced",
            max_iter=500,
            random_state=42,
        )),
    ])
    pipeline.fit(X_train, y_train)

    # 6. Evaluation on Held-Out Test Set (Unseen Templates)
    y_pred_test = pipeline.predict(X_test)
    test_acc = accuracy_score(y_test, y_pred_test)
    test_report = classification_report(y_test, y_pred_test, labels=DISASTER_CLASSES, output_dict=True)

    print("\n[4/6] Held-Out Test Set (Unseen Templates) Performance:")
    print(f"      Accuracy: {test_acc * 100:.2f}%")
    print(f"      Macro F1: {test_report['macro avg']['f1-score']:.4f}")
    print(f"      Weighted F1: {test_report['weighted avg']['f1-score']:.4f}")
    for cls in DISASTER_CLASSES:
        if cls in test_report:
            print(f"        {cls:20s} F1: {test_report[cls]['f1-score']:.4f} (Support: {test_report[cls]['support']})")

    # 7. Evaluation on Realistic Non-Template Holdout
    X_real = [s["text"] for s in realistic_data]
    y_real = [s["label"] for s in realistic_data]
    y_pred_real = pipeline.predict(X_real)
    probs_real = pipeline.predict_proba(X_real)
    real_acc = accuracy_score(y_real, y_pred_real)
    real_report = classification_report(y_real, y_pred_real, labels=DISASTER_CLASSES, output_dict=True)

    print("\n[5/6] Realistic Non-Template Holdout Performance:")
    print(f"      Accuracy: {real_acc * 100:.2f}% ({sum(1 for a, b in zip(y_real, y_pred_real) if a == b)}/{len(y_real)})")
    print(f"      Macro F1: {real_report['macro avg']['f1-score']:.4f}")
    print(f"      Weighted F1: {real_report['weighted avg']['f1-score']:.4f}")
    for cls in DISASTER_CLASSES:
        if cls in real_report:
            print(f"        {cls:20s} F1: {real_report[cls]['f1-score']:.4f} (Support: {real_report[cls]['support']})")

    # Calibration & Confidence analysis
    # Brier score across classes (one-vs-rest)
    brier_scores = {}
    classes_list = list(pipeline.classes_)
    for idx, cls in enumerate(classes_list):
        y_real_binary = [1 if y == cls else 0 for y in y_real]
        probs_cls = probs_real[:, idx]
        brier_scores[cls] = round(float(brier_score_loss(y_real_binary, probs_cls)), 4)
    avg_brier = round(float(np.mean(list(brier_scores.values()))), 4)

    # Thresholding evaluation on realistic holdout
    threshold_results = {}
    for th in [0.25, 0.35, 0.50, 0.65]:
        passed = 0
        correct_passed = 0
        for i in range(len(y_real)):
            max_prob = float(np.max(probs_real[i]))
            pred = y_pred_real[i]
            if max_prob >= th:
                passed += 1
                if pred == y_real[i]:
                    correct_passed += 1
        prec_at_th = round(correct_passed / passed, 4) if passed > 0 else 0.0
        coverage = round(passed / len(y_real), 4)
        threshold_results[str(th)] = {
            "passed_count": passed,
            "coverage": coverage,
            "precision_when_accepted": prec_at_th,
        }
    print("\n      Threshold Acceptance Analysis (Realistic Holdout):")
    for th, res in threshold_results.items():
        print(f"        Threshold {th}: Coverage {res['coverage']*100:.1f}%, Precision {res['precision_when_accepted']*100:.1f}%")

    # 8. Save Artifacts
    model_artifact_path = models_dir / "disaster_nlp_pipeline.joblib"
    joblib.dump(pipeline, model_artifact_path)
    print(f"\n[6/6] Saved trained pipeline to: {model_artifact_path}")

    metadata = {
        "model_type": "TfidfVectorizer(ngram=(1,2), max_features=6000) + LogisticRegression(C=3.0, balanced)",
        "classes": DISASTER_CLASSES,
        "is_synthetic": True,
        "synthetic_data_declaration": (
            "Training corpus of 2,880 samples generated via template slot-filling with Indian English/slang "
            "and typo injection. High held-out template accuracy reflects synthetic generation structure. "
            "Model also evaluated on 108 hand-written non-template realistic emergency sentences."
        ),
        "total_corpus_size": len(corpus),
        "training_samples": len(X_train),
        "heldout_test_samples": len(X_test),
        "train_template_count": len(train_groups),
        "test_template_count": len(test_groups),
        "heldout_test_metrics": {
            "accuracy": round(float(test_acc), 4),
            "macro_f1": round(float(test_report["macro avg"]["f1-score"]), 4),
            "weighted_f1": round(float(test_report["weighted avg"]["f1-score"]), 4),
            "per_class_f1": {cls: round(float(test_report[cls]["f1-score"]), 4) for cls in DISASTER_CLASSES if cls in test_report},
        },
        "realistic_holdout_samples": len(realistic_data),
        "realistic_holdout_metrics": {
            "accuracy": round(float(real_acc), 4),
            "macro_f1": round(float(real_report["macro avg"]["f1-score"]), 4),
            "weighted_f1": round(float(real_report["weighted avg"]["f1-score"]), 4),
            "per_class_f1": {cls: round(float(real_report[cls]["f1-score"]), 4) for cls in DISASTER_CLASSES if cls in real_report},
            "mean_brier_score": avg_brier,
            "brier_per_class": brier_scores,
            "threshold_analysis": threshold_results,
        },
        "recommended_confidence_threshold": 0.35,
        "random_seed": 42,
    }

    metadata_path = models_dir / "nlp_model_metadata.json"
    with open(metadata_path, "w", encoding="utf-8") as f:
        json.dump(metadata, f, indent=2)
    print(f"      Saved model metadata to: {metadata_path}")
    print("\nNLP pipeline training and evaluation complete.")

if __name__ == "__main__":
    build_and_train()
