"""Labelled example complaints used to train the built-in AI models.

Each example is (category, priority, text). English, Kannada and Kannada typed in
English letters are included. This is a SMALL starter set: the model also learns from
complaints that officers review in the system (see "AI Lab"), so accuracy improves as
real data is added. Add more sentences here to improve it further.
"""
EXAMPLES = []


def _add(category, priority, *sentences):
    for s in sentences:
        EXAMPLES.append((category, priority, s))


# ------------------------------------------------------------------ Road Damage
_add("Road Damage", "High",
     "Huge pothole in the middle of the highway causing accidents",
     "Deep pothole near the school gate, bikes are skidding and falling",
     "Road caved in after heavy rain, dangerous for vehicles",
     "Bridge has big cracks and part of the railing has collapsed",
     "Open trench dug in the road without any barricade, very dangerous at night",
     "Large sinkhole has formed on the main road",
     "Road completely washed away by flood, vehicles cannot pass",
     "Broken road divider is causing accidents every day")
_add("Road Damage", "Medium",
     "Many potholes on the main road near the bus stand",
     "Road surface is broken and full of cracks",
     "Pothole on the street outside my house is getting bigger",
     "Tar has come off the road and loose gravel is everywhere",
     "Speed breaker is damaged and needs repair",
     "Road is badly damaged after pipeline work and was not re-laid",
     "Footpath tiles are broken and uneven",
     "Uneven road with deep ruts near the market",
     "Damaged road in our colony needs resurfacing",
     "Potholes filled with rain water on the road to the hospital",
     "Road repair work left half done for months")
_add("Road Damage", "Low",
     "Road marking paint has faded near the circle",
     "Small crack on the road near the temple",
     "Request to widen the narrow village road",
     "Road needs fresh asphalt, it is very dusty",
     "Zebra crossing lines are not visible")
_add("Road Damage", "High",
     "ರಸ್ತೆಯಲ್ಲಿ ದೊಡ್ಡ ಗುಂಡಿ ಇದೆ, ಅಪಘಾತ ಆಗುವ ಸಾಧ್ಯತೆ ಇದೆ")
_add("Road Damage", "Medium",
     "ರಸ್ತೆ ಹಾಳಾಗಿದೆ, ದುರಸ್ತಿ ಮಾಡಿ",
     "ನಮ್ಮ ಬೀದಿಯ ರಸ್ತೆಯಲ್ಲಿ ಗುಂಡಿಗಳು ಬಿದ್ದಿವೆ",
     "ರಸ್ತೆ ಮೇಲೆ ಡಾಂಬರು ಕಿತ್ತುಹೋಗಿದೆ",
     "raste mele dodda gundi ide",
     "raste haalagide repair maadi")

# ---------------------------------------------------------------------- Garbage
_add("Garbage", "High",
     "Dead animal lying on the road and spreading infection",
     "Medical waste dumped near the hospital entrance",
     "Garbage heap is on fire and smoke is spreading",
     "Overflowing garbage near the school causing a disease outbreak",
     "Rotting garbage attracting stray dogs and rats near the children's park")
_add("Garbage", "Medium",
     "Garbage has not been collected for a week in our street",
     "Garbage bins are overflowing near the market",
     "Waste is piled up at the corner and stinking",
     "Municipal garbage truck did not come this week",
     "Plastic waste scattered all over the road",
     "Open dumping of waste near the lake",
     "Dustbin is broken and garbage is spread on the road",
     "Rubbish and trash dumped on the vacant plot",
     "Illegal dumping of construction debris on the roadside",
     "Foul smell from the garbage heap in our locality",
     "Waste collection vehicle skipped our lane again")
_add("Garbage", "Low",
     "Request to place a dustbin at the bus stop",
     "Need more dustbins in the park",
     "Street sweeping is not done regularly",
     "Garbage collection time should be changed to morning",
     "Litter near the footpath needs cleaning")
_add("Garbage", "High",
     "ಸತ್ತ ಪ್ರಾಣಿ ರಸ್ತೆಯಲ್ಲಿ ಬಿದ್ದಿದೆ, ರೋಗ ಹರಡುವ ಭಯ")
_add("Garbage", "Medium",
     "ಕಸ ಸಂಗ್ರಹಣೆ ಮಾಡಿಲ್ಲ, ಕಸದ ರಾಶಿ ಬಿದ್ದಿದೆ",
     "ಕಸದ ತೊಟ್ಟಿ ತುಂಬಿ ಹರಿಯುತ್ತಿದೆ, ದುರ್ವಾಸನೆ ಬರುತ್ತಿದೆ",
     "ರಸ್ತೆ ಬದಿಯಲ್ಲಿ ಕಸ ಸುರಿಯುತ್ತಿದ್ದಾರೆ",
     "kasa tegeyuttilla kasa rashi bidde",
     "kasa tumbi hariyuttide vaasane barutide")

# ------------------------------------------------------------------ Streetlight
_add("Streetlight", "High",
     "Live electric wire hanging from the street light pole",
     "Streetlight pole is leaning and may fall on the road",
     "Street light pole is sparking, shock risk during rain",
     "Whole road is dark at night and robberies are happening",
     "Electric pole fallen on the road with wires exposed")
_add("Streetlight", "Medium",
     "Street light is not working for three nights",
     "Streetlights are not glowing in our colony",
     "Lamp post bulb is fused near the circle",
     "No light on the entire road after sunset",
     "Street lights keep blinking and turning off",
     "The light on the lane pole is out and it is very dark",
     "Several street lamps on the highway stretch are off")
_add("Streetlight", "Low",
     "Streetlight is dim and needs a brighter bulb",
     "Request to install a new street light in our lane",
     "Street light timer is wrong, it switches on late",
     "Light on the park pole is not working",
     "Street light stays on during the day and wastes electricity")
_add("Streetlight", "High",
     "ವಿದ್ಯುತ್ ತಂತಿ ಕಂಬದಿಂದ ಜೋತು ಬಿದ್ದಿದೆ, ಅಪಾಯ")
_add("Streetlight", "Medium",
     "ಬೀದಿ ದೀಪ ಉರಿಯುತ್ತಿಲ್ಲ, ರಾತ್ರಿ ಕತ್ತಲೆ",
     "ಕಂಬದ ದೀಪ ಕೆಟ್ಟಿದೆ",
     "street light uriyuttilla ratri kattale",
     "deepa kettide kambada deepa")

# ----------------------------------------------------------------- Water Supply
_add("Water Supply", "High",
     "Main water pipe burst and water is flooding the road",
     "Contaminated drinking water causing illness in the area",
     "Water pipeline leakage mixing with sewage, people are falling sick",
     "No drinking water supply for five days in the whole village",
     "Dirty yellow smelly water coming from the tap, children are sick")
_add("Water Supply", "Medium",
     "Water pipe is leaking on the roadside since Monday",
     "Low pressure water supply in our colony",
     "Water supply timing is irregular",
     "Tap water is not coming since two days",
     "Leaking tap at the public water point is wasting water",
     "Borewell hand pump is not working",
     "Overhead water tank is overflowing and water is getting wasted",
     "Water meter is damaged and leaking",
     "Pipeline leakage near the junction, clean water flowing on the road")
_add("Water Supply", "Low",
     "Request for a new public water tap in our lane",
     "Need a water connection for a new house",
     "Water tanker timing should be informed in advance",
     "Water bill amount is wrong")
_add("Water Supply", "High",
     "ಕುಡಿಯುವ ನೀರು ಕಲುಷಿತವಾಗಿದೆ, ಜನರು ಅನಾರೋಗ್ಯ")
_add("Water Supply", "Medium",
     "ನೀರಿನ ಪೈಪ್ ಒಡೆದು ನೀರು ಸೋರುತ್ತಿದೆ",
     "ಎರಡು ದಿನಗಳಿಂದ ನಲ್ಲಿಯಲ್ಲಿ ನೀರು ಬರುತ್ತಿಲ್ಲ",
     "neeru baruttilla nalli neeru pipe odedide")

# --------------------------------------------------------------------- Drainage
_add("Drainage", "High",
     "Open manhole without a cover near the school gate",
     "Sewage water overflowing onto the road and entering houses",
     "Drain overflow flooding houses after rain",
     "Manhole cover missing on the main road, a child may fall in",
     "Sewage pipe burst and dirty water is flowing in the street")
_add("Drainage", "Medium",
     "Drain is blocked and water is stagnating",
     "Blocked gutter smells bad and mosquitoes breed",
     "Choked drainage near the market",
     "Stagnant dirty water on the street breeding mosquitoes",
     "Sewer line is leaking in our lane",
     "Drain cover is broken",
     "Silt in the drain needs cleaning before the monsoon",
     "Stinking open drain beside the road",
     "Rain water is not flowing out, the storm drain is full of plastic")
_add("Drainage", "Low",
     "Request to construct a drain along the new road",
     "Cleaning of the storm water drain is needed",
     "Drain slab has shifted",
     "Need a covered drain near the park")
_add("Drainage", "High",
     "ಮ್ಯಾನ್‌ಹೋಲ್ ಮುಚ್ಚಳ ಇಲ್ಲ, ಅಪಾಯ",
     "ಒಳಚರಂಡಿ ನೀರು ರಸ್ತೆಗೆ ಹರಿಯುತ್ತಿದೆ")
_add("Drainage", "Medium",
     "ಚರಂಡಿ ಕಟ್ಟಿಕೊಂಡಿದೆ, ಕೊಳಕು ನೀರು ನಿಂತಿದೆ",
     "chaluve kattikondide kolaku neeru nintide",
     "manhole mucchala illa chaluve")

# ------------------------------------------------------------ Public Infrastructure
_add("Public Infrastructure", "High",
     "Collapsed compound wall of the school may fall on children",
     "Bus shelter roof collapsed on the road",
     "Dangerous dilapidated building near the market may collapse",
     "Playground swing is broken with sharp iron rods",
     "Public toilet roof is falling down")
_add("Public Infrastructure", "Medium",
     "Public bench in the park is broken",
     "Bus stop shelter is damaged and needs repair",
     "Park gate and fencing are broken",
     "Community hall windows are broken",
     "Public toilet is dirty and the doors are broken",
     "Government school compound wall is damaged",
     "Signboard has fallen down at the junction",
     "Damaged public property near the bus stand",
     "Vandalised statue and park railing")
_add("Public Infrastructure", "Low",
     "Request to paint the park walls",
     "Park needs more benches",
     "Name board of the street is missing",
     "Need a bus shelter at the village entrance",
     "Footpath railings are rusted")
_add("Public Infrastructure", "High",
     "ಶಾಲೆಯ ಕಾಂಪೌಂಡ್ ಗೋಡೆ ಕುಸಿದಿದೆ")
_add("Public Infrastructure", "Medium",
     "ಉದ್ಯಾನದ ಬೆಂಚ್ ಮುರಿದಿದೆ",
     "ಬಸ್ ನಿಲ್ದಾಣದ ಛಾವಣಿ ಹಾಳಾಗಿದೆ")

# ------------------------------------------------------------------------ Other
_add("Other", "High",
     "A fallen tree is blocking the road",
     "Tree is leaning towards the electric wires and may fall",
     "Cattle are roaming on the highway and causing accidents")
_add("Other", "Medium",
     "Stray dogs are creating a nuisance in our area",
     "Loud music from the marriage hall late at night",
     "Encroachment on the footpath by shops",
     "Mosquito menace in our locality, request fogging",
     "Tree branches hanging dangerously over the road",
     "Noise pollution from the factory",
     "Unauthorised construction on public land")
_add("Other", "Low",
     "Illegal hoardings and banners on the roadside",
     "Parking problem on the main road",
     "Request for a public library in our town",
     "Need a playground for children in our area")
