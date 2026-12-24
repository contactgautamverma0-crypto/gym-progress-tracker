"""The exercise library: common gym exercises, how to do them, and what they train.

Each guide has a short description, three steps, a tip, the muscles it
works, and pictures of a model at the start and finish of the movement.
Guides are matched to logged exercises by name, so "Bench press",
"Barbell bench press" and "Flat bench" all find the same guide.

The pictures and muscle diagrams in static/exercises are from the free tier
of RepDB (repdb.co), used with the credit link its license asks for. The
text here is the app's own.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple


def name_key(name: str) -> str:
    """How names are matched: case, spaces, hyphens and punctuation don't matter."""
    return " ".join(re.findall(r"[a-z0-9]+", (name or "").lower()))


GROUPS = (
    ("chest", "Chest"),
    ("back", "Back"),
    ("shoulders", "Shoulders"),
    ("arms", "Arms"),
    ("legs", "Legs"),
    ("core", "Core"),
)
GROUP_NAMES = dict(GROUPS)

EQUIPMENT = (
    ("barbell", "Barbell"),
    ("dumbbell", "Dumbbells"),
    ("cable", "Cable"),
    ("machine", "Machine"),
    ("bodyweight", "Bodyweight"),
    ("kettlebell", "Kettlebell"),
)
EQUIPMENT_NAMES = dict(EQUIPMENT)
LOG_EQUIPMENT = {"barbell": "barbell", "dumbbell": "dumbbell"}  # everything else logs as "other"

# Each muscle has a diagram in static/exercises/muscles/<key>.webp
MUSCLES = (
    ("chest", "Chest"),
    ("front_delts", "Front shoulders"),
    ("side_delts", "Side shoulders"),
    ("rear_delts", "Rear shoulders"),
    ("traps", "Traps"),
    ("lats", "Lats"),
    ("upper_back", "Upper back"),
    ("lower_back", "Lower back"),
    ("biceps", "Biceps"),
    ("brachialis", "Brachialis"),
    ("triceps", "Triceps"),
    ("forearms", "Forearms"),
    ("abs", "Abs"),
    ("obliques", "Obliques"),
    ("deep_core", "Deep core"),
    ("hip_flexors", "Hip flexors"),
    ("glutes", "Glutes"),
    ("side_glutes", "Side glutes"),
    ("quads", "Quads"),
    ("hamstrings", "Hamstrings"),
    ("adductors", "Inner thighs"),
    ("calves", "Calves"),
    ("soleus", "Soleus"),
)
MUSCLE_NAMES = dict(MUSCLES)

CREDIT_URL = "https://repdb.co"


@dataclass(frozen=True)
class Guide:
    slug: str
    name: str
    group: str
    equipment: str
    primary: Tuple[str, ...]
    secondary: Tuple[str, ...]
    summary: str
    steps: Tuple[str, str, str]
    tip: str
    aliases: Tuple[str, ...] = ()
    pictures: Tuple[str, ...] = ("start", "peak")  # files are static/exercises/<slug>-<picture>.webp

    @property
    def log_equipment(self) -> str:
        return LOG_EQUIPMENT.get(self.equipment, "other")

    @property
    def equipment_name(self) -> str:
        return EQUIPMENT_NAMES[self.equipment]

    @property
    def group_name(self) -> str:
        return GROUP_NAMES[self.group]

    @property
    def muscles(self) -> Tuple[str, ...]:
        return self.primary + self.secondary

    def picture(self, which: str) -> str:
        return f"exercises/{self.slug}-{which}.webp"

    @property
    def cover(self) -> str:
        """The picture on the library card: the finish position, which shows the move best."""
        return self.picture(self.pictures[-1])


def muscle_picture(muscle: str) -> str:
    return f"exercises/muscles/{muscle}.webp"


GUIDES: Tuple[Guide, ...] = (
    # ---------- Chest ----------
    Guide(
        "bench-press",
        "Bench press",
        "chest",
        "barbell",
        ("chest",),
        ("triceps", "front_delts"),
        "The classic chest builder. Lie on a flat bench and press the bar from your chest to straight arms.",
        (
            "Lie with your eyes under the bar, feet flat and shoulder blades squeezed together.",
            "Lower the bar to your lower chest, elbows about 45 degrees from your sides.",
            "Press it back up until your arms are straight over your shoulders.",
        ),
        "Keep your shoulder blades pinned to the bench the whole time.",
        ("Barbell bench press", "Flat bench press", "Flat bench", "Bench", "Flat barbell bench press"),
    ),
    Guide(
        "incline-bench-press",
        "Incline bench press",
        "chest",
        "barbell",
        ("chest",),
        ("front_delts", "triceps"),
        "Works the upper chest. Press a barbell from your upper chest on a bench set to about 30 degrees.",
        (
            "Set the bench to about 30 degrees and lie with your eyes under the bar.",
            "Lower the bar to your upper chest, just below your collarbones.",
            "Press it back up until your arms are straight over your shoulders.",
        ),
        "Keep your shoulder blades squeezed together and your feet flat on the floor.",
        ("Incline barbell bench press", "Incline bench", "Incline barbell press", "Incline press"),
    ),
    Guide(
        "decline-bench-press",
        "Decline bench press",
        "chest",
        "barbell",
        ("chest",),
        ("triceps", "front_delts"),
        "Works the lower chest. Press a barbell on a bench tilted head-down.",
        (
            "Hook your legs under the pads and lie back on the decline bench.",
            "Lower the bar to your lower chest, elbows about 45 degrees from your sides.",
            "Press it back up until your arms are straight.",
        ),
        "Have a spotter hand you the bar, and sit up slowly when you're done.",
        ("Decline barbell bench press", "Decline bench", "Decline barbell press", "Decline press"),
    ),
    Guide(
        "dumbbell-bench-press",
        "Dumbbell bench press",
        "chest",
        "dumbbell",
        ("chest",),
        ("triceps", "front_delts"),
        "Like the bench press, but each arm works on its own, with a deeper stretch. Press dumbbells on a flat bench.",
        (
            "Lie on a flat bench with a dumbbell in each hand above your chest.",
            "Lower them to the sides of your chest, elbows about 45 degrees from your sides.",
            "Press them back up and slightly together until your arms are straight.",
        ),
        "Kick the dumbbells up off your knees as you lie back, rather than lifting them from the floor.",
        (
            "DB bench press",
            "Flat dumbbell press",
            "Flat dumbbell bench press",
            "Dumbbell chest press",
            "DB press",
            "Dumbbell press",
        ),
    ),
    Guide(
        "incline-dumbbell-press",
        "Incline dumbbell press",
        "chest",
        "dumbbell",
        ("chest",),
        ("front_delts", "triceps"),
        "Works the upper chest. Press dumbbells up from a bench set to about 30 degrees.",
        (
            "Set the bench to about 30 degrees and sit back with a dumbbell at each shoulder.",
            "Press the dumbbells up and slightly together until your arms are straight.",
            "Lower them slowly to the sides of your upper chest.",
        ),
        "A low incline works the chest; a steep one turns it into a shoulder press.",
        ("Incline db press", "Incline dumbbell bench press", "Incline DB press", "Dumbbell incline press"),
    ),
    Guide(
        "decline-dumbbell-press",
        "Decline dumbbell press",
        "chest",
        "dumbbell",
        ("chest",),
        ("triceps", "front_delts"),
        "Works the lower chest with dumbbells. Press them up on a bench tilted head-down.",
        (
            "Hook your legs under the pads and lie back with a dumbbell at each side of your chest.",
            "Press the dumbbells up and slightly together until your arms are straight.",
            "Lower them slowly to the sides of your lower chest.",
        ),
        "Bring the dumbbells to your chest before you sit up at the end of a set.",
        ("Decline DB press", "Decline dumbbell bench press"),
    ),
    Guide(
        "dumbbell-fly",
        "Dumbbell fly",
        "chest",
        "dumbbell",
        ("chest",),
        ("front_delts",),
        "Stretches and works your chest. Lie on a flat bench and open your arms out wide.",
        (
            "Lie on a flat bench with the dumbbells above your chest, palms facing each other.",
            "With a slight bend in your elbows, lower them out to the sides until you feel a stretch.",
            "Bring them back up over your chest, like hugging a tree.",
        ),
        "Go lighter than you think. Keep the same elbow bend and stop at a comfortable stretch.",
        ("Dumbbell flyes", "Dumbbell flys", "DB fly", "Flat dumbbell fly", "Chest fly"),
    ),
    Guide(
        "incline-dumbbell-fly",
        "Incline dumbbell fly",
        "chest",
        "dumbbell",
        ("chest",),
        ("front_delts",),
        "Works the upper chest with a big stretch. Do flies on a bench set to about 30 degrees.",
        (
            "Set the bench to about 30 degrees and hold the dumbbells above your chest.",
            "With a slight bend in your elbows, lower them out to the sides.",
            "Bring them back together over your upper chest.",
        ),
        "Keep the incline low, or your shoulders take over.",
        ("Incline dumbbell flyes", "Incline DB fly", "Incline fly", "Incline flyes"),
    ),
    Guide(
        "decline-dumbbell-fly",
        "Decline dumbbell fly",
        "chest",
        "dumbbell",
        ("chest",),
        ("front_delts",),
        "Works the lower chest. Do flies on a bench tilted head-down.",
        (
            "Hook your legs under the pads and lie back with the dumbbells above your chest.",
            "With a slight bend in your elbows, lower them out to the sides.",
            "Bring them back together over your lower chest.",
        ),
        "Keep the weights light and the movement slow.",
        ("Decline dumbbell flyes", "Decline DB fly", "Decline fly", "Decline flyes"),
    ),
    Guide(
        "push-up",
        "Push-up",
        "chest",
        "bodyweight",
        ("chest",),
        ("triceps", "front_delts", "abs"),
        "Needs no equipment. Lower your chest to the floor and push back up, keeping your body straight.",
        (
            "Hands just wider than your shoulders, body in a straight line from head to heels.",
            "Lower your chest towards the floor, elbows angled back.",
            "Push the floor away until your arms are straight.",
        ),
        "Squeeze your glutes and stomach so your hips don't sag.",
        ("Push up", "Pushup", "Push-ups", "Press-up", "Press up"),
    ),
    Guide(
        "dips",
        "Dips",
        "chest",
        "bodyweight",
        ("chest", "triceps"),
        ("front_delts",),
        "Builds the lower chest and triceps. Lower yourself between parallel bars and press back up.",
        (
            "Hold the bars with straight arms and your feet off the floor.",
            "Lean forward a little and lower until your upper arms are about level with the floor.",
            "Press back up to straight arms.",
        ),
        "Lean forward for more chest, stay upright for more triceps.",
        ("Dip", "Chest dips", "Parallel bar dips", "Bar dips", "Tricep dips"),
    ),
    Guide(
        "cable-fly",
        "Cable fly",
        "chest",
        "cable",
        ("chest",),
        ("front_delts",),
        "Keeps tension on the chest the whole way. Bring two cable handles together in front of you.",
        (
            "Set both pulleys high, take a handle in each hand and step forward.",
            "With a slight bend in your elbows, sweep your hands down and together.",
            "Squeeze your chest, then let your arms open slowly.",
        ),
        "Keep the same elbow bend from start to finish, like hugging a tree.",
        ("Cable crossover", "Cable flyes", "Cable chest fly", "Crossover", "Cable flys"),
    ),
    Guide(
        "machine-chest-press",
        "Machine chest press",
        "chest",
        "machine",
        ("chest",),
        ("triceps", "front_delts"),
        "An easy way to press heavy for your chest. Sit in the machine and push the handles forward.",
        (
            "Set the seat so the handles line up with the middle of your chest, and sit with your back on the pad.",
            "Push the handles forward until your arms are straight.",
            "Let them come back slowly until you feel a stretch across your chest.",
        ),
        "Keep your shoulder blades back against the pad and don't slam your elbows straight.",
        ("Chest press", "Chest press machine", "Seated chest press"),
    ),
    Guide(
        "pec-deck",
        "Pec deck",
        "chest",
        "machine",
        ("chest",),
        ("front_delts",),
        "Squeezes your chest with a fixed path. Bring the handles together in front of you.",
        (
            "Set the seat so the handles are at chest height and sit with your back on the pad.",
            "With a slight bend in your elbows, bring the handles together in front of your chest.",
            "Squeeze, then let your arms open slowly until you feel a stretch.",
        ),
        "Keep the same elbow bend the whole time, and don't let the weights touch between reps.",
        ("Pec deck fly", "Pec fly", "Machine fly", "Machine chest fly", "Butterfly machine"),
    ),
    # ---------- Back ----------
    Guide(
        "deadlift",
        "Deadlift",
        "back",
        "barbell",
        ("glutes", "hamstrings", "lower_back"),
        ("quads", "traps", "forearms"),
        "Lift the bar from the floor to standing. Trains almost the whole back of your body.",
        (
            "Bar over the middle of your feet. Hinge down and grip it just outside your legs.",
            "Brace, then push the floor away, keeping the bar against your legs.",
            "Stand tall with your hips through, then lower it the same way.",
        ),
        "Keep your back flat. Bend at your hips, not your spine.",
        ("Conventional deadlift", "Barbell deadlift", "Deadlifts"),
    ),
    Guide(
        "pull-up",
        "Pull-up",
        "back",
        "bodyweight",
        ("lats",),
        ("biceps", "upper_back", "rear_delts"),
        "The best bodyweight back exercise. Hang from a bar and pull your chin over it.",
        (
            "Hang from the bar with your hands just wider than your shoulders, palms facing away.",
            "Pull your elbows down towards your ribs.",
            "Get your chin over the bar, then lower all the way down.",
        ),
        "Can't do one yet? Use a band, or lower yourself slowly from the top.",
        ("Pull up", "Pullup", "Pull-ups", "Wide grip pull-up"),
    ),
    Guide(
        "lat-pulldown",
        "Lat pulldown",
        "back",
        "cable",
        ("lats",),
        ("biceps", "upper_back", "rear_delts"),
        "Builds a wider back. Sit under the pulley and pull the bar down to your upper chest.",
        (
            "Sit with your thighs under the pads and take a wide grip on the bar.",
            "Lean back slightly and pull the bar to your upper chest, elbows driving down.",
            "Let the bar rise slowly until your arms are straight.",
        ),
        "Pull with your elbows, not your hands, and keep your shoulders down.",
        ("Lat pull down", "Pulldown", "Lat pulldowns", "Wide grip lat pulldown", "Cable pulldown"),
    ),
    Guide(
        "seated-cable-row",
        "Seated cable row",
        "back",
        "cable",
        ("lats", "upper_back"),
        ("biceps", "rear_delts", "lower_back"),
        "Thickens the middle of your back. Sit at a low pulley and row the handle to your stomach.",
        (
            "Sit with your feet on the plates, knees soft, and hold the handle with straight arms.",
            "Pull the handle to your stomach, squeezing your shoulder blades together.",
            "Let your arms straighten slowly without rounding your back.",
        ),
        "Keep your chest up and don't rock your body to move the weight.",
        ("Cable row", "Seated row", "Low row", "Seated cable rows"),
    ),
    Guide(
        "barbell-row",
        "Barbell row",
        "back",
        "barbell",
        ("lats", "upper_back"),
        ("biceps", "rear_delts", "lower_back"),
        "A heavy back builder. Bend over and row the bar to your lower chest.",
        (
            "Hinge forward with a flat back, knees soft, bar hanging at arm's length.",
            "Pull the bar to your lower chest, elbows going back past your body.",
            "Lower it under control and keep your back still.",
        ),
        "Hold your torso at the same angle for every rep.",
        ("Bent over row", "Bent-over barbell row", "Barbell bent over row", "Bent over barbell row", "BB row"),
    ),
    Guide(
        "one-arm-dumbbell-row",
        "One-arm dumbbell row",
        "back",
        "dumbbell",
        ("lats", "upper_back"),
        ("biceps", "rear_delts"),
        "Trains each side of your back on its own. Support yourself on a bench and row a dumbbell.",
        (
            "Put one knee and hand on the bench and let the dumbbell hang under your shoulder.",
            "Row it up to your hip, keeping your elbow close to your side.",
            "Lower it slowly until your arm is straight.",
        ),
        "Pull towards your hip, not your chest, and keep your back flat.",
        ("Dumbbell row", "Single arm dumbbell row", "One arm row", "DB row", "Single-arm row"),
    ),
    Guide(
        "face-pull",
        "Face pull",
        "back",
        "cable",
        ("rear_delts", "upper_back"),
        ("traps",),
        "Great for shoulder health and posture. Pull a rope towards your face with your elbows high.",
        (
            "Set the pulley at head height, hold the rope ends and step back.",
            "Pull the rope towards your face, hands moving apart.",
            "Finish with your elbows high and out, then return slowly.",
        ),
        "Go light and pause at your face for a second on every rep.",
        ("Face pulls", "Cable face pull", "Rope face pull"),
    ),
    Guide(
        "machine-row",
        "Machine row",
        "back",
        "machine",
        ("lats", "upper_back"),
        ("biceps", "rear_delts"),
        "Builds your back without straining your lower back. Sit at the machine and row the handles to your body.",
        (
            "Set the seat so the handles are level with your lower chest and sit tall.",
            "Pull the handles back, driving your elbows past your body and squeezing your shoulder blades.",
            "Let your arms straighten slowly without leaning forward.",
        ),
        "Pull with your elbows, not your hands, and keep your chest up.",
        ("Seated machine row", "Machine seated row", "Chest supported row", "Row machine", "Plate loaded row"),
    ),
    Guide(
        "assisted-pull-up",
        "Assisted pull-up",
        "back",
        "machine",
        ("lats",),
        ("biceps", "upper_back"),
        "A pull-up with a pad that takes some of your weight. Great for working up to your first real one.",
        (
            "Kneel on the pad and grab the handles, hands just wider than your shoulders.",
            "Pull your elbows down towards your ribs until your chin is over the bar.",
            "Lower yourself slowly until your arms are straight.",
        ),
        "More weight on the stack means more help. Use less as you get stronger.",
        (
            "Assisted pull-ups",
            "Assisted pull up",
            "Assisted pullup",
            "Machine assisted pull-up",
            "Assisted pull-up machine",
        ),
    ),
    Guide(
        "back-extension",
        "Back extension",
        "back",
        "machine",
        ("lower_back",),
        ("glutes", "hamstrings"),
        "Strengthens your lower back in a controlled way. Lean forward against the pad and straighten back up.",
        (
            "Sit in the machine with your upper back against the pad and your feet on the platform.",
            "Push back against the pad until your body is upright.",
            "Lean forward slowly to return to the start.",
        ),
        "Move smoothly and keep it light. Your lower back isn't a muscle to max out.",
        ("Back extensions", "Machine back extension", "Lower back extension", "Back extension machine"),
    ),
    # ---------- Shoulders ----------
    Guide(
        "overhead-press",
        "Overhead press",
        "shoulders",
        "barbell",
        ("front_delts",),
        ("side_delts", "triceps", "traps"),
        "The main shoulder strength lift. Press a bar from your collarbones to straight arms overhead.",
        (
            "Hold the bar at your collarbones with your hands just wider than your shoulders.",
            "Press it straight up, moving your head back slightly to let it pass.",
            "Lock your arms out overhead, then lower it to your collarbones.",
        ),
        "Brace your stomach and squeeze your glutes so you don't lean back.",
        (
            "Military press",
            "Shoulder press",
            "Barbell shoulder press",
            "OHP",
            "Seated barbell press",
            "Seated overhead press",
            "Barbell overhead press",
            "Standing overhead press",
        ),
    ),
    Guide(
        "dumbbell-shoulder-press",
        "Dumbbell shoulder press",
        "shoulders",
        "dumbbell",
        ("front_delts", "side_delts"),
        ("triceps", "traps"),
        "Builds round shoulders and lets each arm work on its own. Press dumbbells overhead.",
        (
            "Hold the dumbbells at shoulder height, palms facing forward.",
            "Press them up until your arms are straight above your head.",
            "Lower them slowly back to your shoulders.",
        ),
        "Don't arch your back. Sit on an upright bench if you find you do.",
        ("Seated dumbbell press", "DB shoulder press", "Seated dumbbell shoulder press"),
    ),
    Guide(
        "lateral-raise",
        "Lateral raise",
        "shoulders",
        "dumbbell",
        ("side_delts",),
        ("front_delts", "traps"),
        "Gives your shoulders width. Raise light dumbbells out to the side, up to shoulder height.",
        (
            "Stand tall with a dumbbell in each hand at your sides.",
            "Lift them out to the side with a slight bend in your elbows.",
            "Stop at shoulder height, then lower slowly.",
        ),
        "Lead with your elbows and keep the weights light.",
        ("Lateral raises", "Side raise", "Side lateral raise", "Dumbbell lateral raise", "Side raises"),
    ),
    Guide(
        "machine-shoulder-press",
        "Machine shoulder press",
        "shoulders",
        "machine",
        ("front_delts", "side_delts"),
        ("triceps",),
        "Lets you press heavy for your shoulders without balancing a bar. Push the handles up overhead.",
        (
            "Set the seat so the handles are at shoulder height and sit with your back on the pad.",
            "Press the handles up until your arms are almost straight.",
            "Lower them slowly back to shoulder height.",
        ),
        "Keep your back on the pad. If you arch to finish a rep, it's too heavy.",
        ("Shoulder press machine", "Seated machine shoulder press", "Machine overhead press"),
    ),
    Guide(
        "reverse-pec-deck",
        "Reverse pec deck",
        "shoulders",
        "machine",
        ("rear_delts",),
        ("upper_back",),
        "Works the backs of your shoulders. Face the machine and sweep the handles out and back.",
        (
            "Sit facing the pad with the handles at shoulder height in front of you.",
            "With a slight bend in your elbows, sweep your arms out and back.",
            "Pause, then bring them forward slowly.",
        ),
        "Go light and think about pushing your hands out wide, not squeezing your shoulder blades.",
        ("Machine reverse fly", "Reverse fly machine", "Rear delt fly", "Rear delt machine", "Reverse fly"),
    ),
    # ---------- Arms ----------
    Guide(
        "barbell-curl",
        "Barbell curl",
        "arms",
        "barbell",
        ("biceps",),
        ("brachialis", "forearms"),
        "The go-to biceps builder. Curl a barbell from your thighs to your shoulders.",
        (
            "Stand tall holding the bar at arm's length, palms facing forward.",
            "Curl it up towards your shoulders, keeping your elbows at your sides.",
            "Lower it slowly until your arms are straight.",
        ),
        "If you have to swing your body, the bar is too heavy.",
        ("Bicep curl", "Biceps curl", "Barbell bicep curl", "EZ bar curl", "Curl"),
    ),
    Guide(
        "hammer-curl",
        "Hammer curl",
        "arms",
        "dumbbell",
        ("brachialis", "forearms"),
        ("biceps",),
        "Builds thicker arms and forearms. Curl dumbbells with your palms facing each other.",
        (
            "Hold the dumbbells at your sides, palms facing your legs.",
            "Curl them up, keeping your palms facing in.",
            "Lower them slowly to your sides.",
        ),
        "Keep your elbows pinned to your sides.",
        ("Hammer curls", "Dumbbell hammer curl", "Neutral grip curl"),
    ),
    Guide(
        "incline-dumbbell-curl",
        "Incline dumbbell curl",
        "arms",
        "dumbbell",
        ("biceps",),
        ("brachialis",),
        "Stretches your biceps more than a standing curl. Sit back on an incline bench and curl, arms hanging.",
        (
            "Set the bench to about 45 degrees and sit back with a dumbbell hanging in each hand.",
            "Curl the dumbbells up, keeping your upper arms pointing at the floor.",
            "Lower them slowly until your arms are straight.",
        ),
        "Keep your shoulders back against the bench the whole time.",
        ("Incline curl", "Incline curls", "Incline DB curl", "Incline bicep curl"),
    ),
    Guide(
        "cable-curl",
        "Cable curl",
        "arms",
        "cable",
        ("biceps",),
        ("brachialis", "forearms"),
        "Keeps tension on your biceps the whole way. Curl a bar from a low pulley.",
        (
            "Face the low pulley and hold the bar with your palms up.",
            "Curl it towards your shoulders, elbows still.",
            "Lower it slowly until your arms are straight.",
        ),
        "Squeeze hard at the top. The cable keeps working where a dumbbell gets easy.",
        ("Cable curls", "Cable bicep curl", "Cable biceps curl"),
    ),
    Guide(
        "triceps-pushdown",
        "Triceps pushdown",
        "arms",
        "cable",
        ("triceps",),
        (),
        "A simple way to grow the back of your arms. Push a bar or rope down from a high pulley.",
        (
            "Face the high pulley and tuck your elbows in at your sides.",
            "Push down until your arms are straight, keeping your elbows still.",
            "Let your hands rise slowly to about chest height.",
        ),
        "Only your forearms should move. If your elbows drift, go lighter.",
        (
            "Tricep pushdown",
            "Triceps push down",
            "Rope pushdown",
            "Cable pushdown",
            "Tricep rope pushdown",
            "Triceps rope pushdown",
            "Pushdown",
        ),
    ),
    Guide(
        "overhead-triceps-extension",
        "Overhead triceps extension",
        "arms",
        "cable",
        ("triceps",),
        (),
        "Stretches and works the long part of your triceps. Extend a rope overhead, facing away from the pulley.",
        (
            "Face away from the pulley with the rope behind your head, elbows pointing forward.",
            "Straighten your arms forward and up.",
            "Bend your elbows to bring the rope back behind your head.",
        ),
        "Keep your elbows close to your head.",
        (
            "Overhead tricep extension",
            "Cable overhead tricep extension",
            "Cable overhead triceps extension",
            "Overhead extension",
            "Rope overhead extension",
        ),
    ),
    Guide(
        "skull-crusher",
        "Skull crusher",
        "arms",
        "barbell",
        ("triceps",),
        (),
        "A classic triceps exercise. Lie on a bench and lower a bar to your forehead.",
        (
            "Lie on a flat bench holding the bar over your chest with straight arms.",
            "Bend your elbows to lower the bar towards your forehead.",
            "Straighten your arms to press it back up.",
        ),
        "Keep your elbows pointing at the ceiling, not out to the sides.",
        ("Skull crushers", "Lying tricep extension", "Lying triceps extension", "EZ bar skull crusher"),
    ),
    Guide(
        "machine-preacher-curl",
        "Machine preacher curl",
        "arms",
        "machine",
        ("biceps",),
        ("brachialis",),
        "Isolates your biceps with your arms on a pad, so you can't swing. Curl the handle up to your shoulders.",
        (
            "Set the seat so your armpits sit at the top of the pad, then grab the handle with palms up.",
            "Curl the handle up towards your shoulders.",
            "Lower it slowly until your arms are almost straight.",
        ),
        "Don't let your elbows lift off the pad.",
        ("Preacher curl machine", "Preacher curl", "Preacher curls", "Machine curl"),
    ),
    Guide(
        "seated-dip-machine",
        "Seated dip machine",
        "arms",
        "machine",
        ("triceps",),
        ("chest", "front_delts"),
        "Works your triceps like a dip, without holding up your whole body. Push the handles down.",
        (
            "Sit with your back on the pad and hold the handles by your sides.",
            "Push the handles down until your arms are straight.",
            "Let them rise slowly until your elbows are bent to about 90 degrees.",
        ),
        "Keep your elbows tucked in and your shoulders down.",
        ("Dip machine", "Machine dip", "Machine dips", "Seated dip", "Triceps dip machine"),
    ),
    # ---------- Legs ----------
    Guide(
        "back-squat",
        "Back squat",
        "legs",
        "barbell",
        ("quads", "glutes"),
        ("hamstrings", "lower_back", "adductors"),
        "The king of leg exercises. With the bar on your upper back, squat down and stand back up.",
        (
            "Bar on your upper back, feet shoulder width, stomach braced.",
            "Sit your hips back and down until your thighs are level with the floor.",
            "Drive up through your whole foot to standing.",
        ),
        "Let your knees travel over your toes and keep your chest up.",
        ("Squat", "Barbell squat", "Squats", "Barbell back squat", "High bar squat", "Low bar squat"),
    ),
    Guide(
        "romanian-deadlift",
        "Romanian deadlift",
        "legs",
        "barbell",
        ("hamstrings", "glutes"),
        ("lower_back",),
        "Builds your hamstrings and glutes. Hinge forward with the bar close to your legs, then stand back up.",
        (
            "Stand tall holding the bar at your thighs, knees soft.",
            "Push your hips back and slide the bar down your legs until you feel a stretch.",
            "Squeeze your glutes to stand back up.",
        ),
        "Your hips move back, not down. It's a hinge, not a squat.",
        ("RDL", "Romanian deadlifts", "Barbell Romanian deadlift", "Stiff leg deadlift"),
    ),
    Guide(
        "leg-press",
        "Leg press",
        "legs",
        "machine",
        ("quads", "glutes"),
        ("hamstrings", "adductors"),
        "Heavy leg training with your back supported. Lower the sled towards your chest and press it away.",
        (
            "Sit back with your feet shoulder width on the plate and release the safeties.",
            "Lower the sled until your knees are bent to about 90 degrees.",
            "Press it back up without locking your knees hard.",
        ),
        "Stop lowering before your lower back lifts off the seat.",
        ("Leg press machine", "45 degree leg press", "Sled leg press", "Leg presses"),
    ),
    Guide(
        "walking-lunge",
        "Walking lunge",
        "legs",
        "bodyweight",
        ("quads", "glutes"),
        ("hamstrings", "side_glutes"),
        "Trains each leg and your balance. Step forward into a lunge, then bring your back foot through.",
        (
            "Stand tall, hands on your hips or holding dumbbells at your sides.",
            "Take a long step and lower until both knees are bent to about 90 degrees.",
            "Push through your front foot and step through into the next lunge.",
        ),
        "Keep your front knee in line with your toes.",
        ("Lunge", "Lunges", "Walking lunges", "Dumbbell lunge", "Forward lunge", "Dumbbell walking lunge"),
    ),
    Guide(
        "bulgarian-split-squat",
        "Bulgarian split squat",
        "legs",
        "dumbbell",
        ("quads", "glutes"),
        ("hamstrings", "adductors"),
        "A tough single-leg squat. Rest your back foot on a bench and lower on your front leg.",
        (
            "Stand a long step in front of a bench with the top of your back foot on it.",
            "Lower straight down until your front thigh is level with the floor.",
            "Drive up through your front foot.",
        ),
        "Lean forward a little for more glutes, stay upright for more quads.",
        ("Bulgarian split squats", "Split squat", "Rear foot elevated split squat", "BSS"),
    ),
    Guide(
        "goblet-squat",
        "Goblet squat",
        "legs",
        "kettlebell",
        ("quads", "glutes"),
        ("hamstrings", "abs"),
        "The easiest squat to learn. Hold a kettlebell or dumbbell at your chest and squat deep.",
        (
            "Hold the weight against your chest, feet a little wider than your shoulders.",
            "Squat down between your knees, keeping your chest up.",
            "Stand back up, pushing through your whole foot.",
        ),
        "Let your elbows brush the inside of your knees at the bottom.",
        ("Goblet squats", "Kettlebell goblet squat", "Dumbbell goblet squat"),
    ),
    Guide(
        "leg-extension",
        "Leg extension",
        "legs",
        "machine",
        ("quads",),
        (),
        "Isolates the front of your thighs. Sit in the machine and straighten your legs against the pad.",
        (
            "Sit back with the pad on your lower shins and your knees in line with the pivot.",
            "Straighten your legs and squeeze at the top.",
            "Lower slowly back to the start.",
        ),
        "Hold the handles so your hips stay down on the seat.",
        ("Leg extensions", "Knee extension", "Quad extension"),
    ),
    Guide(
        "lying-leg-curl",
        "Lying leg curl",
        "legs",
        "machine",
        ("hamstrings",),
        ("calves",),
        "Isolates the back of your thighs. Lie face down and curl the pad towards your glutes.",
        (
            "Lie face down with the pad just above your heels and knees just off the bench.",
            "Curl your heels towards your glutes.",
            "Lower slowly until your legs are almost straight.",
        ),
        "Keep your hips pressed into the bench.",
        ("Leg curl", "Hamstring curl", "Leg curls", "Lying hamstring curl"),
    ),
    Guide(
        "hip-thrust",
        "Hip thrust",
        "legs",
        "barbell",
        ("glutes",),
        ("hamstrings", "side_glutes"),
        "The best glute builder. With your upper back on a bench, drive the bar up with your hips.",
        (
            "Sit with your upper back against a bench and the bar over your hips.",
            "Drive your hips up until your body is level from shoulders to knees.",
            "Squeeze your glutes at the top, then lower.",
        ),
        "Tuck your chin and keep your shins upright at the top.",
        ("Hip thrusts", "Barbell hip thrust"),
    ),
    Guide(
        "standing-calf-raise",
        "Standing calf raise",
        "legs",
        "machine",
        ("calves",),
        ("soleus",),
        "Builds your calves. Rise up onto your toes, then lower your heels for a stretch.",
        (
            "Stand with the balls of your feet on the platform and the pads on your shoulders.",
            "Rise up as high as you can onto your toes.",
            "Lower your heels below the platform for a full stretch.",
        ),
        "Pause at the top and bottom. Don't bounce.",
        ("Calf raise", "Calf raises", "Standing calf raises", "Machine calf raise"),
    ),
    Guide(
        "hack-squat",
        "Hack squat",
        "legs",
        "machine",
        ("quads",),
        ("glutes", "adductors"),
        "A squat on a sled, with your back supported. Great for building your quads.",
        (
            "Stand on the platform with your back and shoulders against the pads, feet shoulder width.",
            "Release the safeties and squat down until your thighs are level with the platform.",
            "Push through your whole foot to stand back up.",
        ),
        "Feet lower on the platform work more quads; higher works more glutes.",
        ("Hack squats", "Machine hack squat", "Hack squat machine"),
    ),
    Guide(
        "smith-machine-squat",
        "Smith machine squat",
        "legs",
        "machine",
        ("quads", "glutes"),
        ("hamstrings", "adductors"),
        "A squat with the bar on fixed rails, so you can focus on your legs instead of balance.",
        (
            "Set the bar at shoulder height, step under it and rest it on your upper back.",
            "Unhook it and squat down until your thighs are level with the floor.",
            "Drive up through your whole foot to standing.",
        ),
        "Set the safety stops just below your lowest point before you start.",
        ("Smith squat", "Smith squats", "Smith machine squats"),
    ),
    Guide(
        "seated-leg-curl",
        "Seated leg curl",
        "legs",
        "machine",
        ("hamstrings",),
        ("calves",),
        "Isolates the back of your thighs while seated. Curl the pad down and back under the seat.",
        (
            "Sit with the pad just above your heels and the thigh pad snug on your legs.",
            "Curl your heels down and back under the seat.",
            "Let your legs straighten slowly.",
        ),
        "Lean forward a little to stretch your hamstrings more.",
        ("Seated leg curls", "Seated hamstring curl", "Seated hamstring curls"),
    ),
    Guide(
        "hip-abduction",
        "Hip abduction",
        "legs",
        "machine",
        ("side_glutes",),
        ("glutes",),
        "Works the sides of your glutes. Sit in the machine and push your knees apart.",
        (
            "Sit with the pads on the outside of your knees and your back on the pad.",
            "Push your knees out as wide as you can.",
            "Let them come back together slowly.",
        ),
        "Lean forward slightly to work your glutes even more.",
        ("Hip abductor", "Hip abductions", "Abductor machine", "Hip abduction machine", "Outer thigh machine"),
    ),
    Guide(
        "hip-adduction",
        "Hip adduction",
        "legs",
        "machine",
        ("adductors",),
        (),
        "Works your inner thighs. Sit in the machine and squeeze your knees together.",
        (
            "Sit with the pads on the inside of your knees, legs spread.",
            "Squeeze your knees together.",
            "Let them open slowly back to the start.",
        ),
        "Control the way back out; that's where the work is.",
        ("Hip adductor", "Hip adductions", "Adductor machine", "Hip adduction machine", "Inner thigh machine"),
    ),
    Guide(
        "seated-calf-raise",
        "Seated calf raise",
        "legs",
        "machine",
        ("soleus",),
        ("calves",),
        "Works the deep calf muscle, the soleus. Sit with the pad on your knees and raise your heels.",
        (
            "Sit with the balls of your feet on the platform and the pad on top of your knees.",
            "Push up onto your toes as high as you can.",
            "Lower your heels slowly for a full stretch.",
        ),
        "With your knees bent, the soleus does the work. Standing calf raises hit the rest.",
        ("Seated calf raises", "Seated calf machine", "Seated calf raise machine"),
    ),
    # ---------- Core ----------
    Guide(
        "plank",
        "Plank",
        "core",
        "bodyweight",
        ("abs", "deep_core"),
        ("lower_back",),
        "Builds a strong, steady core. Hold your body in a straight line on your forearms.",
        (
            "Rest on your forearms with your elbows under your shoulders.",
            "Lift your hips so your body is straight from head to heels.",
            "Hold it, breathing steadily, and keep your hips level.",
        ),
        "Squeeze your glutes and pull your belly button in.",
        ("Planks", "Forearm plank", "Front plank"),
        ("main",),
    ),
    Guide(
        "hanging-leg-raise",
        "Hanging leg raise",
        "core",
        "bodyweight",
        ("abs", "hip_flexors"),
        ("obliques",),
        "A hard abs exercise. Hang from a bar and lift your knees or legs up in front of you.",
        (
            "Hang from a pull-up bar with straight arms.",
            "Lift your knees up towards your chest without swinging.",
            "Lower your legs slowly.",
        ),
        "Curl your pelvis up at the top to make your abs do the work.",
        ("Hanging leg raises", "Hanging knee raise", "Leg raise", "Hanging knee raises"),
    ),
    Guide(
        "cable-crunch",
        "Cable crunch",
        "core",
        "cable",
        ("abs",),
        ("obliques",),
        "Lets you add weight to your abs training. Kneel under a high pulley and crunch down.",
        (
            "Kneel facing the pulley, holding the rope beside your head.",
            "Crunch down, bringing your elbows towards your knees.",
            "Rise back up slowly, keeping the tension on your abs.",
        ),
        "Round your spine to crunch. Don't just bend at the hips.",
        ("Cable crunches", "Kneeling cable crunch", "Rope crunch"),
    ),
    Guide(
        "machine-crunch",
        "Machine crunch",
        "core",
        "machine",
        ("abs",),
        ("obliques",),
        "Adds weight to your crunches. Sit in the machine and curl your chest towards your knees.",
        (
            "Sit with your feet hooked in and hold the handles by your shoulders.",
            "Crunch forward, curling your chest down towards your knees.",
            "Come back up slowly, keeping your abs tight.",
        ),
        "Round your spine to crunch. Pulling with your arms doesn't count.",
        ("Ab crunch machine", "Ab machine", "Crunch machine", "Machine seated crunch", "Seated crunch machine"),
    ),
)


BY_SLUG: Dict[str, Guide] = {guide.slug: guide for guide in GUIDES}
_BY_NAME: Dict[str, Guide] = {}
for _guide in GUIDES:
    for _name in (_guide.name,) + _guide.aliases:
        _BY_NAME.setdefault(name_key(_name), _guide)


def find(name: str) -> Optional[Guide]:
    """The guide for an exercise name, if there is one."""
    return _BY_NAME.get(name_key(name))


def trains(guide: Guide, muscle: str) -> bool:
    """Whether a guide counts for a muscle filter: it's one of the main muscles.

    Muscles that only help, like your abs keeping you straight in a push-up, don't count,
    unless no exercise has that muscle as a main one (the soleus, say).
    """
    if any(muscle in other.primary for other in GUIDES):
        return muscle in guide.primary
    return muscle in guide.muscles


def filtered(group: str = "", muscle: str = "", equipment: str = "", query: str = "") -> List[Guide]:
    """Guides matching every filter given. Searching looks at names and aliases."""
    words = name_key(query).split()
    out = []
    for guide in GUIDES:
        if group and guide.group != group:
            continue
        if muscle and not trains(guide, muscle):
            continue
        if equipment and guide.equipment != equipment:
            continue
        if words:
            haystack = " ".join(name_key(n) for n in (guide.name,) + guide.aliases)
            if not all(word in haystack for word in words):
                continue
        out.append(guide)
    return out


def related(guide: Guide, count: int = 4) -> List[Guide]:
    """Other guides for the same main muscle, then the same group."""
    same_muscle = [g for g in GUIDES if g is not guide and guide.primary[0] in g.primary]
    same_group = [g for g in GUIDES if g is not guide and g.group == guide.group and g not in same_muscle]
    return (same_muscle + same_group)[:count]
