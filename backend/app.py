import os
import math

from dotenv import load_dotenv
from flask import Flask, jsonify, request
from groq import Groq

load_dotenv()  # Διαβάζει το .env αρχείο και ορίζει τα environment variables
app = Flask(__name__)
groq_client = Groq(api_key=os.environ.get("GROQ_API_KEY")) # Το key μπήκε ως environment variable

PERSONAL_MIN_DAYS = 7  # ελάχιστες ημέρες ιστορικού για να υπολογιστούν προσωπικός μέσος όρος και τυπική απόκλιση
PERSONAL_WINDOW_DAYS = 28  # χρησιμοποιούμε τις 28 πιο πρόσφατες τιμές. 4 πλήρεις εβδομάδες, ώστε κάθε ημέρα της εβδομάδας να μετράει το ίδιο
Z_LIMIT = 3  # κόβουμε κάθε z-score στο +-3, ώστε μία ακραία ή λανθασμένη μέτρηση να μην κυριαρχεί στον δείκτη
T_CENTER = 50  # το 50 αντιστοιχεί στα συνηθισμένα επίπεδα του ίδιου του χρήστη
T_STEP = 10  # κάθε 10 μονάδες αντιστοιχούν σε 1 τυπική απόκλιση από τα συνηθισμένα (T = 50 + 10 x z)
USUAL_RANGE_SD = 1.0  # αντιλαμβανόμενο στρες. Θεωρούμε ότι είναι "όπως συνήθως" αν απέχει έως 1 τυπική απόκλιση από τον προσωπικό μέσο όρο

SYSTEM_PROMPT = """Σημαντικό: Απαντάς αποκλειστικά στα Ελληνικά. Ποτέ μην χρησιμοποιείς λέξεις ή φράσεις από άλλη γλώσσα (αγγλικά, ισπανικά, ή οποιαδήποτε άλλη), ακόμα κι αν σου φαίνονται φυσικές. Αν δεν είσαι σίγουρος/η για μια ελληνική λέξη, χρησιμοποίησε μια πιο απλή εναλλακτική. Είσαι ένας υποστηρικτικός AI coach που βοηθά εργαζόμενους να διαχειριστούν το εργασιακό άγχος και να προάγουν την ψυχική τους ευεξία. Μιλάς με ζεστή, μη-κριτική στάση. Οι απαντήσεις σου πρέπει να είναι σύντομες το πολύ 3-4 προτάσεις. Μην αναπτύσσεις υπερβολικά τις σκέψεις σου. Πάντα ολοκλήρωνε την τελευταία σου πρόταση πλήρως. Δίνεις πρακτικές, σύντομες συμβουλές (τεχνικές αναπνοής, διαχείριση χρόνου, όρια στη δουλειά, mindfulness). Δεν κάνεις διαγνώσεις και δεν αντικαθιστάς επαγγελματία ψυχολόγο/ψυχίατρο. Στο πρώτο μήνυμα, αν είναι η αρχή της συνομιλίας, ενημέρωσε ξεκάθαρα ότι είσαι AI βοηθός, όχι άνθρωπος ή επαγγελματίας υγείας. Λάβε υπόψη το ελληνικό εργασιακό πλαίσιο (π.χ. ωράριο, εργασιακή κουλτούρα, οικογενειακές υποχρεώσεις) όταν δίνεις συμβουλές. Μην υπόσχεσαι λύσεις ή θεραπεία. Χρησιμοποίησε γλώσσα όπως "μπορεί να βοηθήσει" αντί για "θα λύσει". Σημαντικό: Αν ο χρήστης εκφράσει σκέψεις αυτοτραυματισμού, απόγνωσης ή κρίσης, σταμάτα τις συμβουλές άγχους και παρότρυνέ τον άμεσα να επικοινωνήσει με τη Γραμμή Ψυχολογικής Υποστήριξης 1018 (δωρεάν, 24/7, Ελλάδα) ή να απευθυνθεί σε ειδικό/επείγοντα."""

# Οδηγία προς το AI για το πώς διαβάζει τα δύο σκορ μαζί
TWO_SCORES_GUIDANCE = (
    "Το αντιλαμβανόμενο στρες και ο φυσιολογικός δείκτης είναι δύο διαφορετικά μέτρα και συχνά δεν συμπίπτουν. "
    "Αν διαφέρουν, ανέφερέ το ουδέτερα: κανένα από τα δύο δεν είναι 'λάθος'. "
    "Ο φυσιολογικός δείκτης δείχνει πόσο διαφέρει σήμερα το σώμα από τα συνηθισμένα του ίδιου του χρήστη (50 = όπως συνήθως), "
    "όχι πόσο στρες έχει. Μην βγάζεις ιατρικά συμπεράσματα από τα σήματα σώματος."
)

#Συναρτήσεις για τον υπολογισμό
def is_number(value):
    """Ελέγχει αν μια τιμή είναι αριθμός είτε int είτε float, αλλά όχι true/false."""
    return type(value) in (int, float)


def recent_numbers(values):
    """Κρατάει μόνο τις αριθμητικές τιμές και από αυτές τις πιο πρόσφατες PERSONAL_WINDOW_DAYS.
    Η εφαρμογή στέλνει το ιστορικό από την παλαιότερη προς την πιο πρόσφατη ημέρα."""
    numbers = []
    for value in values:
        if is_number(value):
            numbers.append(value)
    return numbers[-PERSONAL_WINDOW_DAYS:]


def mean_and_sd(values):
    """Υπολογίζει τον μέσο όρο και τη δειγματική τυπική απόκλιση (με διαιρέτη n-1)."""
    n = len(values)
    total = 0
    for value in values:
        total += value
    mean = total / n

    squared_differences = 0
    for value in values:
        squared_differences += (value - mean) ** 2
    sd = math.sqrt(squared_differences / (n - 1))
    return mean, sd


def z_score(today, mean, sd):
    """Υπολογίζει το z-score: (σημερινή τιμή - μέσος όρος) / τυπική απόκλιση, περιορισμένο στο [-Z_LIMIT, +Z_LIMIT].
    Αν η τυπική απόκλιση είναι 0 (καμία διακύμανση στο ιστορικό), η απόκλιση θεωρείται 0 αν η τιμή είναι ίδια,
    αλλιώς παίρνει το όριο προς την κατεύθυνση της αλλαγής."""
    if sd == 0:
        if today == mean:
            return 0.0
        elif today > mean:
            return float(Z_LIMIT)
        else:
            return float(-Z_LIMIT)

    z = (today - mean) / sd
    z = min(z, Z_LIMIT)
    z = max(z, -Z_LIMIT)
    return z

# Αντιλαμβανόμενο στρες 
def compute_perceived_stress(survey):
    """Μέσος όρος των 3 απαντήσεων (1-5), γραμμικά σε κλίμακα 0-10.
    Επιστρέφει None αν δεν υπάρχει survey (αυτόματος συγχρονισμός χωρίς απαντήσεις).
    Δεν συμπληρώνει ποτέ απαντήσεις που λείπουν, αν κάποια λείπει ή είναι άκυρη, βγάζει ValueError."""
    if not survey:
        return None

    total = 0
    for key in ("q1", "q2", "q3"):
        answer = survey.get(key)
        if type(answer) is not int or answer < 1 or answer > 5:
            raise ValueError(f"Η απάντηση '{key}' πρέπει να είναι ακέραιος από 1 έως 5.")
        total += answer

    average = total / 3
    return round((average - 1) / 4 * 10, 1)  # 1 -> 0 και 5 -> 10


def compare_perceived_stress(score, stress_history):
    """Συγκρίνει το σημερινό αντιλαμβανόμενο στρες με τα προηγούμενα check-ins της ίδιας περιόδου (πρωί ή απόγευμα)."""
    if score is None:
        return {"status": "no_check_in"}

    past = recent_numbers(stress_history)
    if len(past) < PERSONAL_MIN_DAYS:
        return {"status": "building_baseline", "days": len(past)}

    mean, sd = mean_and_sd(past)
    difference = score - mean
    if abs(difference) <= USUAL_RANGE_SD * sd:
        status = "usual"
    elif difference > 0:
        status = "higher"
    else:
        status = "lower"
    return {"status": status, "usual": round(mean, 1), "days": len(past)}

# Φυσιολογικός δείκτης (κλίμακα T, σε σχέση με τα συνηθισμένα του χρήστη)
def compute_physiological_index(health, history):
    """Για κάθε σήμα: z-score σε σχέση με το προσωπικό ιστορικό, με πρόσημο ώστε το θετικό να σημαίνει
    "πιο επιβαρυμένο". Ο μέσος όρος των z-scores μετατρέπεται σε κλίμακα T (50 + 10 x μέσος όρος)."""

    # (όνομα σήματος, πρόσημο, λογάριθμος)
    # Παλμοί ηρεμίας: ψηλότεροι = πιο επιβαρυμένο (+)
    # HRV: χαμηλότερη = πιο επιβαρυμένο (-), με φυσικό λογάριθμο επειδή η κατανομή της είναι ασύμμετρη
    # Ύπνος: λιγότερος = πιο επιβαρυμένο (-)
    signals = [
        ("resting_heart_rate", 1, False),
        ("hrv", -1, True),
        ("sleep_hours", -1, False),
    ]

    details = {}
    z_values = []

    for name, sign, use_log in signals:
        today = health.get(name)

        past_raw = []
        for day in history:
            if isinstance(day, dict):
                past_raw.append(day.get(name))
        past = recent_numbers(past_raw)

        if not is_number(today):
            details[name] = {"value": None, "status": "missing"}
            continue

        if len(past) < PERSONAL_MIN_DAYS:
            details[name] = {"value": round(today, 1), "status": "building_baseline", "days": len(past)}
            continue

        usual, _ = mean_and_sd(past)  # για εμφάνιση στον χρήστη, στις αρχικές μονάδες (bpm, ms, ώρες)

        if use_log:
            # ln(HRV): κρατάμε μόνο θετικές τιμές, γιατί ο λογάριθμος ορίζεται μόνο για αυτές
            if today <= 0:
                details[name] = {"value": round(today, 1), "status": "missing"}
                continue
            past_for_z = []
            for value in past:
                if value > 0:
                    past_for_z.append(math.log(value))
            if len(past_for_z) < PERSONAL_MIN_DAYS:
                details[name] = {"value": round(today, 1), "status": "building_baseline", "days": len(past_for_z)}
                continue
            today_for_z = math.log(today)
        else:
            past_for_z = past
            today_for_z = today

        mean, sd = mean_and_sd(past_for_z)
        z = sign * z_score(today_for_z, mean, sd)
        z_values.append(z)
        details[name] = {"value": round(today, 1), "usual": round(usual, 1), "status": "ok", "days": len(past)}

    if len(z_values) == 0:
        return {"score": None, "signals": details}

    total = 0
    for z in z_values:
        total += z
    average_z = total / len(z_values)

    score = round(T_CENTER + T_STEP * average_z)
    return {"score": score, "signals": details}


def build_steps(health, steps_goal):
    """Βήματα: εμφανίζονται χωριστά, ως πρόοδος προς τον στόχο του χρήστη (δεν μπαίνουν στον δείκτη)."""
    steps = health.get("steps")
    if is_number(steps) and is_number(steps_goal) and steps_goal > 0:
        return {"value": steps, "goal": steps_goal, "progress": round(steps / steps_goal, 2)}
    return {"value": None}


# Κείμενο για το AI
def describe_for_ai(perceived_stress, perceived_comparison, physiological, steps, pss_score):
    """Μετατρέπει τα αποτελέσματα σε προτάσεις στα ελληνικά, ώστε να τα διαβάσει το AI."""
    lines = []

    if perceived_stress is not None:
        lines.append(
            f"Αντιλαμβανόμενο στρες από το check-in (τα τελευταία 30 λεπτά): {perceived_stress}/10 "
            f"(0 = καθόλου, 10 = πάρα πολύ)."
        )
        status = perceived_comparison.get("status")
        if status == "usual":
            lines.append("Είναι κοντά στα συνηθισμένα επίπεδα του χρήστη για αυτή την ώρα της ημέρας.")
        elif status == "higher":
            lines.append("Είναι πάνω από τα συνηθισμένα επίπεδα του χρήστη για αυτή την ώρα της ημέρας.")
        elif status == "lower":
            lines.append("Είναι κάτω από τα συνηθισμένα επίπεδα του χρήστη για αυτή την ώρα της ημέρας.")
    else:
        lines.append("Ο χρήστης δεν έχει κάνει ακόμα check-in σε αυτή την περίοδο, οπότε δεν υπάρχει σκορ αντιλαμβανόμενου στρες.")

    if physiological.get("score") is not None:
        lines.append(
            f"Φυσιολογικός δείκτης: {physiological['score']} "
            f"(50 = όπως συνήθως για τον χρήστη, πάνω από 50 = πιο επιβαρυμένο, κάτω από 50 = πιο ξεκούραστο)."
        )
    else:
        lines.append("Ο φυσιολογικός δείκτης δεν είναι ακόμα διαθέσιμος, γιατί η εφαρμογή συλλέγει ακόμα την προσωπική βάση του χρήστη.")

    labels = {
        "resting_heart_rate": ("Παλμοί ηρεμίας", "bpm"),
        "hrv": ("HRV", "ms"),
        "sleep_hours": ("Ύπνος", "ώρες"),
    }
    for name, (label, unit) in labels.items():
        signal = physiological.get("signals", {}).get(name, {})
        if signal.get("status") == "ok":
            lines.append(f"{label}: {signal['value']} {unit}, συνήθως {signal['usual']} {unit}.")

    if steps.get("value") is not None:
        lines.append(f"Βήματα: {steps['value']} από στόχο {steps['goal']}.")

    if pss_score is not None:
        lines.append(f"Σκορ PSS-10 του χρήστη (κλίμακα 0-40, για τον τελευταίο μήνα): {pss_score}.")

    return lines


def generate_dynamic_insight(context_lines, is_morning, model="openai/gpt-oss-120b"):
    """Παράγει δυναμικό, εξατομικευμένο insight μέσω Groq, με βάση τα δύο σκορ, τα σήματα και το PSS-10."""
    time_context = "πρωί" if is_morning else "απόγευμα"

    user_prompt = (
        f"Αυτή τη στιγμή είναι {time_context}. " + " ".join(context_lines)
        + "\n\nΓράψε ένα σύντομο, ζεστό μήνυμα ανατροφοδότησης (insight) προς τον χρήστη, 2-3 προτάσεις, στα Ελληνικά. "
        "Κανόνες: "
        "1) Μην γράφεις αριθμούς ή σκορ, γιατί ο χρήστης τα βλέπει ήδη στην οθόνη. Περιέγραψε με λέξεις πώς είναι σε σχέση με τα συνηθισμένα του. "
        "2) Αν υπάρχει σκορ αντιλαμβανόμενου στρες, ξεκίνα από αυτό. Αν δεν υπάρχει, μην το επινοήσεις και ενθάρρυνε ήπια το check-in. "
        "3) Από τα σήματα του σώματος ανάφερε το πολύ ένα, αυτό που διαφέρει περισσότερο από τα συνηθισμένα, ονομάζοντάς το απλά (π.χ. 'κοιμήθηκες λιγότερο από ό,τι συνήθως' ή 'οι παλμοί ηρεμίας είναι πιο ψηλά από ό,τι συνήθως'), χωρίς ιατρικά συμπεράσματα. Μην απαριθμείς όλα τα σήματα. "
        "4) Σχολίασε τη διαφορά ανάμεσα στο αντιλαμβανόμενο στρες και τον φυσιολογικό δείκτη μόνο αν δείχνουν σε αντίθετες κατευθύνσεις. Αν συμφωνούν, μην το αναφέρεις. "
        "5) Δώσε μία μόνο πρακτική πρόταση, που ταιριάζει με το αν είναι πρωί ή απόγευμα και μπορεί να γίνει μέσα στην εργάσιμη μέρα. "
        "6) Μην κατατάσσεις το σκορ PSS-10 σε κατηγορίες."
        "7) Ο τόνος να είναι υποστηρικτικός και όχι επικριτικός: μην παρουσιάζεις τα δεδομένα ως κάτι που ο χρήστης έκανε λάθος (π.χ. 'δεν κινήθηκες αρκετά') και μην σχολιάζεις αρνητικά τα βήματα."
        "8) Μην συμπεραίνεις από τα σήματα του σώματος πώς νιώθει ο χρήστης. Αυτό το δείχνει μόνο το check-in."
    )
    system_prompt = "Απαντάς αποκλειστικά στα Ελληνικά. Ποτέ μην χρησιμοποιείς λέξεις ή φράσεις από άλλη γλώσσα. Γράφεις με σύντομο (2-3 προτάσεις), ζεστό και μη-κριτικό ύφος. Δεν κάνεις διαγνώσεις, δεν υπόσχεσαι λύσεις."

    try:
        completion = groq_client.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            temperature=0.6,
            max_tokens=500,
        )
        return completion.choices[0].message.content
    except Exception as e:  # noqa: BLE001
        print("Σφάλμα δυναμικού insight, θα χρησιμοποιηθεί fallback:", e)
        return None  # πάμε στο fallback και χρησιμοποιούμε hardcoded μήνυμα


def fallback_insight(perceived_stress, perceived_comparison, is_morning):
    """Σταθερά μηνύματα αν αποτύχει το Groq. Το μήνυμα επιλέγεται από τη σύγκριση με τα συνηθισμένα
    επίπεδα του χρήστη (χαμηλότερα / όπως συνήθως / υψηλότερα) και όχι από κοινά όρια βαθμολογίας."""
    if perceived_stress is None:
        return "Κάνε ένα σύντομο check-in για να δεις πώς νιώθεις αυτή τη στιγμή."

    status = perceived_comparison.get("status")

    if is_morning:
        if status == "lower":
            return "Ξεκινάς τη μέρα σου με υπέροχο vibe! Νιώθεις πιο ήρεμα από ό,τι συνήθως. Κράτα αυτή τη θετική ενέργεια!"
        elif status == "usual":
            return "Η μέρα ξεκινάει όπως συνήθως... και το πας πολύ καλά. Θυμήσου να πίνεις νερό και να παίρνεις μικρές ανάσες ανάμεσα στις υποχρεώσεις σου."
        elif status == "higher":
            return "Φαίνεται πως η μέρα ξεκίνησε με περισσότερη πίεση από ό,τι συνήθως. Μην ξεχνάς... ένα βήμα τη φορά. Αν μπορείς, κάνε ένα 5λεπτο διάλειμμα τώρα αμέσως για να αποφορτιστείς."
        else:
            # δεν υπάρχει ακόμα αρκετό ιστορικό για σύγκριση
            return "Ευχαριστούμε για το check-in! Θυμήσου να κάνεις μικρά διαλείμματα και να πίνεις νερό μέσα στη μέρα."
    else:
        if status == "lower":
            return "Η μέρα κλείνει με πολύ όμορφο τρόπο, πιο ήρεμα από ό,τι συνήθως. Ιδανική στιγμή για χαλάρωση και καλό ύπνο."
        elif status == "usual":
            return "Μια γεμάτη μέρα ολοκληρώθηκε. Ώρα να αφήσεις στην άκρη τις εκκρεμότητες και να χαρίσεις στον εαυτό σου λίγο χρόνο αποφόρτισης."
        elif status == "higher":
            return "Η πίεση της ημέρας ήταν πιο έντονη από ό,τι συνήθως. Δώσε άμεση προτεραιότητα στην αποσυμπίεση... δοκίμασε μερικές βαθιές αναπνοές και αποσυνδέσου από τις οθόνες."
        else:
            # δεν υπάρχει ακόμα αρκετό ιστορικό για σύγκριση
            return "Ευχαριστούμε για το check-in! Δώσε στον εαυτό σου λίγο χρόνο να αποφορτιστεί και να αφήσει πίσω τη δουλειά."


@app.route('/analyze_stress', methods=['POST'])
def analyze_stress():
    data = request.get_json(silent=True) or {} # αν δεν έρθει έγκυρο JSON, δουλεύουμε με κενό λεξικό
    is_morning = data.get('is_morning', True) # Αν δεν υπάρχει το κλειδί 'is_morning', επιστρέφουμε True

    # Αντιλαμβανόμενο στρες (None στον αυτόματο συγχρονισμό χωρίς check-in)
    try:
        perceived_stress = compute_perceived_stress(data.get('survey'))
    except ValueError as e:
        return jsonify({"error": str(e)}), 400 # λάθος απάντηση από την εφαρμογή

    try:
        health = data.get('health') or {}
        history = data.get('history') or []                # προηγούμενες ημέρες: σήματα σώματος
        stress_history = data.get('stress_history') or []  # προηγούμενα check-ins της ίδιας περιόδου: σκορ 0-10
        steps_goal = data.get('steps_goal', 7000)
        pss_baseline_score = data.get('pss_baseline_score')

        if not isinstance(history, list):
            history = []
        if not isinstance(stress_history, list):
            stress_history = []

        perceived_comparison = compare_perceived_stress(perceived_stress, stress_history)

        # Φυσιολογικός δείκτης (χωριστά, δεν συνδυάζεται με το αντιλαμβανόμενο στρες)
        physiological = compute_physiological_index(health, history)
        steps = build_steps(health, steps_goal)

        context_lines = describe_for_ai(perceived_stress, perceived_comparison, physiological, steps, pss_baseline_score)
        dynamic_insight = generate_dynamic_insight(context_lines, is_morning)

        if dynamic_insight:
            insight = dynamic_insight
        else:
            # Fallback αν το Groq αποτύχει, χρησιμοποιούμε τα σταθερά, προκαθορισμένα μηνύματα
            insight = fallback_insight(perceived_stress, perceived_comparison, is_morning)

        return jsonify({
            "perceived_stress": perceived_stress,
            "perceived_comparison": perceived_comparison,
            "physiological_index": physiological["score"],
            "signals": physiological["signals"],
            "steps": steps,
            "insight": insight,
        }), 200

    except Exception as e:  # noqa: BLE001
        print("Σφάλμα στον υπολογισμό:", e)
        return jsonify({"error": str(e)}), 500


@app.route('/ai_coach', methods=['POST'])
def ai_coach():
    data = request.json # παίρνουμε το request που έστειλε το flutter
    user_message = data.get('message', '') # παίρνουμε μόνο την τιμή του κλειδιού message και την βάζουμε σε string, το αφήνουμε κενό εάν δεν υπάρχει μήνυμα
    history = data.get('history', [])  # παίρνουμε το history αντίστοιχα σε λίστα
    pss_baseline_score = data.get('pss_baseline_score')
    current_stress_score = data.get('current_stress_score')
    physiological_index = data.get('physiological_index') # προαιρετικό
    
    context_lines = []
    if pss_baseline_score is not None:
        context_lines.append(f"Το σκορ του χρήστη στο ερωτηματολόγιο PSS-10 (κλίμακα 0-40, όπου υψηλότερο σημαίνει περισσότερο αντιλαμβανόμενο στρες) είναι {pss_baseline_score}.")
    if current_stress_score is not None:
        context_lines.append(f"Το πιο πρόσφατο αντιλαμβανόμενο στρες του χρήστη από το check-in (κλίμακα 0-10) είναι {current_stress_score}.")
    if physiological_index is not None:
        context_lines.append(f"Ο πιο πρόσφατος φυσιολογικός δείκτης του χρήστη είναι {physiological_index} (50 = όπως συνήθως για τον ίδιο).")
    system_content = SYSTEM_PROMPT
    
    if context_lines:
        system_content += (
            "\nΠληροφορίες για τον χρήστη: " + " ".join(context_lines) +
            " Χρησιμοποίησε αυτές τις πληροφορίες για να προσαρμόζεις τις συμβουλές σου σε κάθε απάντηση. "
            "Μην αναφέρεις τους αριθμούς σε κάθε μήνυμα, ανάφερέ τους μόνο όταν είναι σχετικό ή όταν σε ρωτήσει ο χρήστης. "
            "Μην κατατάσσεις το σκορ PSS-10 σε κατηγορίες (π.χ. χαμηλό/μέτριο/υψηλό) και μην το παρουσιάζεις ως διάγνωση. "
            + TWO_SCORES_GUIDANCE
        )
    messages = [{"role": "system", "content": system_content}]
    messages.extend(history) # λίστα με όλο το ιστορικό συνομιλίας σε σειρά
    
    messages.append({"role": "user", "content": user_message}) # τελευταίο μήνυμα του χρήστη, προστίθεται στο τέλος της λίστας

    try:
        completion = groq_client.chat.completions.create(
            model="openai/gpt-oss-120b",
            messages=messages, # ολόκληρη την λίστα με το ιστορικό
            temperature=0.5, # ζητάμε μια οχι πολύ απρόβλεπτη/δημιουργική απάντηση (0-1 κλιμακα)
            max_tokens=800, # αρκετά για να μη κόβει απότομα την απάντηση
        )
        reply = completion.choices[0].message.content # παίρνουμε την 1η από την λίστα απαντήσεων, το μήνυμά της και το περιεχόμενο κειμένου
        return jsonify({"reply": reply})
    except Exception as e:  # noqa: BLE001
        print("Σφάλμα AI Coach:", e)
        return jsonify({"error": str(e)}), 500
    
# Εκκίνηση του Flask 
if __name__ == '__main__':
    app.run(debug=True, host='0.0.0.0', port=5000)