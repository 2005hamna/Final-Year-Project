"""
BeeGPT - Buzzing Barry's Flask Backend
Image recognition:
  - Plants  -> PlantNet API -> LLaVA fallback
  - Bees    -> LLaVA via Ollama (two-step simple questions)
  - Wasps   -> LLaVA via Ollama (same two-step, with wasp enrichment)
Text chat  -> LLaMA 3.2 1B via Ollama
"""
from concurrent.futures import ThreadPoolExecutor
import base64
import re
import os
import requests
from flask import Flask, request, jsonify, send_from_directory
from flask_cors import CORS
from PIL import Image
import io
import threading

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

app = Flask(__name__, static_folder=BASE_DIR, static_url_path='')
CORS(app)

OLLAMA_BASE  = "http://127.0.0.1:11434"
CHAT_MODEL   = "llama3.2:1b"
VISION_MODEL = "llava"

PLANTNET_API_KEY = "2b10YwfBCsvweDXAGtGCGJ5Cye"
PLANTNET_URL     = "https://my-api.plantnet.org/v2/identify/all"

UK_BEE_TAXA = {
    "Bombus terrestris":  {"common": "Buff-tailed Bumblebee",  "environment": "Nests underground in old rodent burrows",            "note": "One of the first bumblebees to emerge in spring"},
    "Bombus lapidarius":  {"common": "Red-tailed Bumblebee",   "environment": "Prefers wall cavities or underneath rock piles",     "note": "The vivid red tail makes this species easy to spot"},
    "Bombus pascuorum":   {"common": "Common Carder Bee",      "environment": "Nests on the surface in long grass or mossy lawns", "note": "Leave patches of uncut grass to support nesting"},
    "Osmia bicornis":     {"common": "Red Mason Bee",          "environment": "Solitary; uses bee hotels, hollow stems or masonry","note": "Installing a bee hotel is the best way to help this species"},
    "Apis mellifera":     {"common": "Honeybee",               "environment": "Lives in managed hives or hollow tree trunks",      "note": "If you find a swarm, contact a local beekeeper"},
    "Bombus hortorum":    {"common": "Garden Bumblebee",       "environment": "Nests underground, often in old mouse holes",       "note": "Loves foxgloves and other long tubular flowers"},
    "Bombus pratorum":    {"common": "Early Bumblebee",        "environment": "Nests in old bird boxes, grass tussocks or moss",   "note": "One of the earliest spring bumblebees in the UK"},
    "Andrena fulva":      {"common": "Tawny Mining Bee",       "environment": "Solitary; nests in sandy soil or lawns",            "note": "Look for small volcano-shaped soil mounds in your lawn"},
}

UK_WASP_TAXA = {
    "Vespula vulgaris":     {"common": "Common Wasp",         "environment": "Nests in underground cavities or roof spaces",  "note": "Wasps are important predators of garden pests like aphids"},
    "Vespula germanica":    {"common": "German Wasp",         "environment": "Nests underground or in wall cavities",         "note": "One of the most common wasps in the UK"},
    "Dolichovespula media": {"common": "Median Wasp",         "environment": "Builds papery nests in trees and shrubs",       "note": "Larger than common wasps — often mistaken for hornets"},
    "Vespa crabro":         {"common": "European Hornet",     "environment": "Nests in hollow trees or roof spaces",          "note": "Despite their size hornets are rarely aggressive unless provoked"},
    "Polistes dominula":    {"common": "European Paper Wasp", "environment": "Builds small open papery nests under eaves",    "note": "Paper wasps are effective predators of caterpillars"},
}

UK_BEE_COMMON_LOOKUP  = {v["common"].lower(): k for k, v in UK_BEE_TAXA.items()}
UK_WASP_COMMON_LOOKUP = {v["common"].lower(): k for k, v in UK_WASP_TAXA.items()}

SYSTEM_PROMPT = (
    "You are BeeGPT, a factual assistant specialising in UK bees, wasps, and garden plants. "
    "You must follow these rules strictly:\n"
    "1. ONLY answer questions about bees, wasps, plants, and pollinators. "
    "If asked about anything else, say: 'I can only help with bees, plants, and pollinators.'\n"
    "2. NEVER make up facts. If you are not certain, say: "
    "'I am not sure about that — please check a trusted source like the Bumblebee Conservation Trust.'\n"
    "3. NEVER compare species unless you are completely certain the facts are correct.\n"
    "4. Key facts you must always get right:\n"
    "   - Honeybees (Apis mellifera) are SOCIAL and live in large colonies of up to 50,000 bees.\n"
    "   - Bumblebees (Bombus species) are SOCIAL but live in smaller colonies of 50-400 bees.\n"
    "   - The waggle dance is performed by HONEYBEES only, not bumblebees.\n"
    "   - Bumblebees are round and fluffy. Honeybees are slimmer and more golden.\n"
    "   - Solitary bees such as Red Mason Bees and Tawny Mining Bees live alone.\n"
    "5. Use British English. Be friendly but prioritise accuracy over friendliness.\n"
    "6. If a user uploads an image, only describe what the system has identified — "
    "do not add extra species information beyond what was detected."
    "7. NEVER state that honeybees have multiple queens."
    "8. NEVER state that bumblebees are aggressive."
    "9. NEVER state that honeybees or bumblebees are solitary."
)


# ── Guardrails ──────────────────────────────────────────────────
def check_prohibited(text):
    t = text.lower()
    if any(w in t for w in ["kill bees", "exterminate bees", "pesticide", "insecticide"]):
        return "Pest control requests are out of scope. Try planting bee-friendly flowers instead!"
    if any(w in t for w in ["anaphylaxis", "epipen", "allergic reaction to sting"]):
        return "For allergic reactions to stings please consult a medical professional or call 999."
    return None


# ollama interaction functions abstract away the API calls and error handling for both chat and vision models. ensuring that the main logic can call these functions without worrying about the underlying implementation or potential exceptions. the vision function also handles image compression to speed up processing while maintaining enough quality for accurate identification.
def call_ollama_chat(messages, timeout=60):
    resp = requests.post(
        OLLAMA_BASE + "/api/chat",
        json={
            "model": CHAT_MODEL, 
            "stream": False, 
            "messages": messages,
            "options": {
                "temperature": 0.2  # Lower temperature = more factual, less 'imaginative'
            }
        },
        timeout=timeout
    )
    resp.raise_for_status()
    return resp.json().get("message", {}).get("content", "").strip()


def call_ollama_vision(prompt, image_b64, timeout=300):
    clean = image_b64.split(",", 1)[1] if "," in image_b64 else image_b64
    resp = requests.post(
        OLLAMA_BASE + "/api/generate",
        json={"model": VISION_MODEL, "prompt": prompt, "images": [clean], "stream": False},
        timeout=timeout
    )
    resp.raise_for_status()
    return resp.json().get("response", "").strip()


def b64_to_bytes(image_b64):
    clean = image_b64.split(",", 1)[1] if "," in image_b64 else image_b64
    return base64.b64decode(clean)


def compress_image_b64(image_b64):
    try:
        img = Image.open(io.BytesIO(b64_to_bytes(image_b64))).convert("RGB")
        img.thumbnail((512, 512))
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=70)
        return base64.b64encode(buf.getvalue()).decode("utf-8")
    except Exception as e:
        print("[compress error]", e)
        return image_b64.split(",", 1)[1] if "," in image_b64 else image_b64

# insect enrichment is a post-processing step to fill in missing habitat and note information based on known UK bee and wasp species, using both scientific and common names for lookup. it also ensures that all fields are populated with user-friendly defaults if identification was uncertain

def enrich_bee(bee):
    sci    = (bee.get("scientific_name") or "").strip()
    common = (bee.get("common_name")     or "").strip()
    known  = None

    if sci in UK_BEE_TAXA:
        known = UK_BEE_TAXA[sci]
    if not known and common:
        known = UK_BEE_TAXA.get(UK_BEE_COMMON_LOOKUP.get(common.lower()))
    if not known and common:
        for lookup_name, sci_key in UK_BEE_COMMON_LOOKUP.items():
            if lookup_name in common.lower() or common.lower() in lookup_name:
                known = UK_BEE_TAXA[sci_key]
                if not sci:
                    bee["scientific_name"] = sci_key
                break

    if known:
        if not bee.get("common_name") or bee["common_name"] in ("Unknown", "Unknown bee", ""):
            bee["common_name"] = known["common"]
        if not bee.get("environment") or bee["environment"] in ("", "Could not determine habitat."):
            bee["environment"] = known["environment"]
        if not bee.get("note") or bee["note"] == "":
            bee["note"] = known["note"]

    if not bee.get("common_name"):     bee["common_name"]     = "Unidentified bee"
    if not bee.get("scientific_name"): bee["scientific_name"] = "Species unknown"
    if not bee.get("environment"):     bee["environment"]     = "Habitat not determined — try a clearer photo"
    if not bee.get("note"):            bee["note"]            = "Plant wildflowers to support all UK bee species"
    if not bee.get("count"):           bee["count"]           = 1
    return bee


def enrich_wasp(wasp):
    sci    = (wasp.get("scientific_name") or "").strip()
    common = (wasp.get("common_name")     or "").strip()
    known  = None

    if sci in UK_WASP_TAXA:
        known = UK_WASP_TAXA[sci]
    if not known and common:
        known = UK_WASP_TAXA.get(UK_WASP_COMMON_LOOKUP.get(common.lower()))
    if not known and common:
        for lookup_name, sci_key in UK_WASP_COMMON_LOOKUP.items():
            if lookup_name in common.lower() or common.lower() in lookup_name:
                known = UK_WASP_TAXA[sci_key]
                if not sci:
                    wasp["scientific_name"] = sci_key
                break

    if known:
        if not wasp.get("common_name") or wasp["common_name"] in ("Unknown", ""):
            wasp["common_name"] = known["common"]
        if not wasp.get("environment") or wasp["environment"] == "":
            wasp["environment"] = known["environment"]
        if not wasp.get("note") or wasp["note"] == "":
            wasp["note"] = known["note"]

    if not wasp.get("common_name"):     wasp["common_name"]     = "Unidentified wasp"
    if not wasp.get("scientific_name"): wasp["scientific_name"] = "Species unknown"
    if not wasp.get("environment"):     wasp["environment"]     = "Habitat not determined — try a clearer photo"
    if not wasp.get("note"):            wasp["note"]            = "Wasps are important pollinators and pest controllers"
    if not wasp.get("count"):           wasp["count"]           = 1
    return wasp


# insect detection is a two-step process to maximise accuracy while keeping it lightweight:
# 1. LLaVA vision model is asked a simple yes/no question about presence of
#    bees/wasps/hornets to avoid hallucinating species when no insect is present
# 2. If an insect is detected, a second LLaVA question identifies the species   

def identify_bees(image_b64):
    image_b64 = compress_image_b64(image_b64)

    try:
        presence = call_ollama_vision(
            "Is there a bee, bumblebee, wasp, or hornet in this image? Reply with only YES or NO.",
            image_b64
        ).upper()
        print("[LLaVA presence]", presence)
    except Exception as e:
        print("[LLaVA presence error]", e)
        return [{"common_name": "No insect detected", "scientific_name": "",
                 "count": 0, "environment": "", "note": ""}]

    if "NO" in presence and "YES" not in presence:
        return [{"common_name": "No insect detected", "scientific_name": "",
                 "count": 0, "environment": "", "note": ""}]

    try:
        species_answer = call_ollama_vision(
            "What species is the insect in this image? "
            "Is it a bee or a wasp? "
            "Give the type (bee or wasp), common name, and scientific name in brackets. "
            "Example: bee: Buff-tailed Bumblebee (Bombus terrestris) "
            "or wasp: Common Wasp (Vespula vulgaris)",
            image_b64
        )
        print("[LLaVA species]", species_answer)
    except Exception as e:
        print("[LLaVA species error]", e)
        species_answer = ""

    common_name     = ""
    scientific_name = ""
    is_wasp         = False

    if species_answer:
        is_wasp = bool(re.search(r'\b(wasp|hornet)\b', species_answer, re.IGNORECASE))
        match   = re.search(r'\(([A-Z][a-z]+ [a-z]+)\)', species_answer)
        if match:
            scientific_name = match.group(1)
            common_name     = species_answer[:match.start()].strip()
            common_name     = re.sub(r'^(wasp|bee|hornet):\s*', '', common_name, flags=re.IGNORECASE).strip().rstrip(",- ")
        else:
            common_name = re.sub(r'^(wasp|bee|hornet):\s*', '', species_answer, flags=re.IGNORECASE).strip()

    insect = {
        "common_name":     common_name or ("Unidentified wasp" if is_wasp else "Unidentified bee"),
        "scientific_name": scientific_name,
        "count":           1,
        "environment":     "",
        "note":            "",
        "is_wasp":         is_wasp,
    }

    print("[insect before enrich]", insect)
    return [enrich_wasp(insect) if is_wasp else enrich_bee(insect)]



# plant detection first tries the PlantNet API for accurate species identification and pollinator value information. If that fails (e.g. due to API limits or no confident ID), it falls back to LLaVA vision model which can still provide common names and general pollinator value based on the detected plant type, even if the exact species isn't identified
def identify_plants(image_b64):
    results = identify_plants_plantnet(image_b64)
    if results:
        return results
    print("[plants] PlantNet failed, falling back to LLaVA")
    return identify_plants_llava(image_b64)

# plantNet integration uses the official API to identify plants from images. It sends the image as a multipart/form-data POST request and processes the JSON response to extract the top 3 plant identifications, including their common and scientific names. It also enriches the results with pollinator value information based on the scientific or common name, using a predefined lookup of popular garden plants and their value to pollinators.
def identify_plants_plantnet(image_b64):
    try:
        resp = requests.post(
            PLANTNET_URL,
            files={"images": ("plant.jpg", b64_to_bytes(image_b64), "image/jpeg")},
            params={"api-key": PLANTNET_API_KEY, "lang": "en", "include-related-images": "false"},
            timeout=30
        )
        if resp.status_code in (404, 401):
            print(f"[PlantNet] HTTP {resp.status_code}")
            return []
        resp.raise_for_status()

        results = resp.json().get("results", [])
        if not results:
            return []

        plants = []
        for r in results[:3]:
            sp     = r.get("species", {})
            sci    = sp.get("scientificNameWithoutAuthor", "Unknown")
            common = (sp.get("commonNames") or [sci])[0]
            plants.append({
                "common_name":      common,
                "scientific_name":  sci,
                "pollinator_value": get_pollinator_value(sci, common),
            })
        print(f"[PlantNet] Found {len(plants)} plant(s):", [p["common_name"] for p in plants])
        return plants

    except Exception as e:
        print("[PlantNet error]", e)
        return []

# get_pollinator_value provides a user-friendly description of the value of a plant to pollinators based on its scientific or common name. It uses a predefined dictionary of popular garden plants and their known benefits to bees and other pollinators, such as nectar production, pollen availability, and flowering season. If the plant is not in the dictionary, it returns a generic message about providing nectar and pollen for pollinators.
def get_pollinator_value(scientific_name, common_name):
    friendly = {
        "lavandula":     "Excellent nectar source — bees love the long flowering season and return repeatedly",
        "trifolium":     "Clover is one of the most important plants for bumblebees, providing rich nectar all summer",
        "helianthus":    "Rich in pollen — great for solitary bees and honeybees who collect it in large quantities",
        "digitalis":     "Tubular flowers are perfectly shaped for bumblebees to crawl inside and collect nectar",
        "phacelia":      "One of the best bee plants — produces abundant nectar that bees can access easily",
        "borago":        "Borage re-fills with nectar every 2 minutes — bees adore it and visit constantly",
        "echium":        "Viper's bugloss is a top nectar plant, attracting many bee species throughout summer",
        "rosa":          "Single-flowered roses offer good pollen for bees, unlike double varieties with hidden stamens",
        "rubus":         "Bramble flowers are a vital late-summer nectar source when other plants have finished",
        "salix":         "Willows provide crucial early spring pollen when little else is available for emerging queens",
        "hyacinthoides": "Bluebells are a vital early spring nectar source for queen bumblebees emerging from hibernation",
        "crocus":        "Early crocuses are one of the first nectar sources of the year for emerging bees",
        "allium":        "Ornamental alliums attract a huge range of bee species with their long-lasting flower heads",
        "nepeta":        "Catmint is beloved by bumblebees and provides nectar from early summer right through to autumn",
        "echinacea":     "Coneflowers provide pollen-rich centres that are popular with many solitary bee species",
        "symphytum":     "Comfrey is a bumblebee favourite — its tubular flowers are perfectly sized for long-tongued species",
        "malus":         "Apple blossom is an important early nectar and pollen source for honeybees and solitary bees",
        "prunus":        "Cherry and plum blossom provide some of the first nectar of spring for emerging bees",
        "polemonium":    "Jacob's ladder produces nectar-rich flowers that attract bumblebees and solitary bees in spring",
        "linum":         "Flax flowers provide accessible pollen for many bee species, especially solitary bees",
    }
    for genus, value in friendly.items():
        if scientific_name.lower().startswith(genus):
            return value

    c = common_name.lower()
    if "bluebell" in c: return "Bluebells are a vital early spring nectar source for queen bumblebees emerging from hibernation"
    if "clover"   in c: return "Clover is one of the most important nectar plants for bumblebees throughout summer"
    if "daisy"    in c: return "Daisy-type flowers provide accessible pollen and nectar for many short-tongued bee species"
    if "willow"   in c: return "Willows provide crucial early spring pollen when little else is available for emerging queens"
    if "jacob"    in c: return "Jacob's ladder produces nectar-rich flowers that attract bumblebees and solitary bees in spring"
    if "flax"     in c: return "Flax flowers provide accessible pollen for many bee species, especially solitary bees"

    return "Provides nectar and/or pollen for visiting pollinators — a welcome addition to any wildlife garden"

# 
def identify_plants_llava(image_b64):
    image_b64 = compress_image_b64(image_b64)
    try:
        answer = call_ollama_vision(
            "What plants or flowers are visible in this image? "
            "List only the common names, one per line. If no plants, say 'none'.",
            image_b64
        )
        print("[LLaVA plant raw]", answer[:300])
    except Exception as e:
        print("[LLaVA plant error]", e)
        return []

    if not answer or "none" in answer.lower():
        return []

    plants = []
    for line in answer.strip().split("\n"):
        name = re.sub(r'^[\s\-•\d\.\)]+', '', line).strip()
        if name and len(name) > 2:
            plants.append({
                "common_name":      name,
                "scientific_name":  "",
                "pollinator_value": get_pollinator_value("", name)
            })
    return plants



# generate_explanation takes the identified insects and plants along with the user's original message to create a concise, factual summary of the sighting. It constructs a prompt for the chat model that includes only the verified facts about what was detected, the habitat information, and any tips from the data. The model is instructed to avoid adding any extra information or making comparisons, ensuring that the explanation is strictly based on the identified species and their known characteristics.
def generate_explanation(insects, plants, user_message):
    insect_names = ", ".join(
        b["common_name"] for b in insects
        if b.get("common_name") not in ("No insect detected", "No bee detected", "Unidentified bee", "Unidentified wasp", "")
    )
    plant_names = ", ".join(
        p["common_name"] for p in plants
        if p.get("common_name") not in ("No plant detected", "")
    )
    content = (
    "You are BeeGPT, Barry's friendly bee expert. "
    "Use ONLY the following verified facts to write 2-3 sentences. "
    "Do NOT add any extra information or make anything up. "
    "Insects found: " + (insect_names or "none") + ". "
    "Plants found: " + (plant_names or "none") + ". "
    "User asked: " + (user_message or "Please describe what you see.") + " "
    "Write only about what was found. Include the habitat and tip from the data provided. "
    "Do not compare species. Do not state facts about species not found. "
    "Use British English. Keep it friendly and short."
)
    try:
        return call_ollama_chat([{"role": "user", "content": content}], timeout=60)
    except Exception as e:
        print("[explanation error]", e)
        return "Great nature sighting! " + (insect_names or "") + (" near " + plant_names if plant_names else "") + "."


# lask routes handle the web requests for the application. the root route serves the main index.html page, while the /contact-page route serves a contact form. the /chat route processes incoming chat messages and images, performing insect and plant identification and generating a response based on the findings. The /health route provides a simple status check for the backend services, including Ollama and PlantNet API connectivity
@app.route("/")
def index():
    return send_from_directory(BASE_DIR, 'index.html')

@app.route("/contact-page")
def contact_page():
    return send_from_directory(BASE_DIR, 'contact.html')

@app.route("/chat", methods=["POST"])
def chat():
    data         = request.get_json(force=True) or {}
    user_message = data.get("message", "").strip()
    image_b64    = data.get("image", None)

    print("IMAGE RECEIVED:", "YES len=" + str(len(image_b64)) if image_b64 else "NO")
    print("MESSAGE:", user_message)

    if user_message:
        blocked = check_prohibited(user_message)
        if blocked:
            return jsonify({"reply": blocked, "sources": []})

    if image_b64:
        compressed = compress_image_b64(image_b64)
        with ThreadPoolExecutor(max_workers=2) as executor:
            future_insects = executor.submit(identify_bees,   compressed)
            future_plants  = executor.submit(identify_plants, compressed)
            insects = future_insects.result()
            plants  = future_plants.result()

        explanation = generate_explanation(insects, plants, user_message)
        lines = ["**🐝 BeeGPT Analysis**\n"]

        real_insects = [b for b in insects if b.get("common_name") not in ("No insect detected", "No bee detected", "")]
        if real_insects:
            total = sum(b.get("count", 1) for b in real_insects)
            lines.append(f"**Insects detected:** {total} across {len(real_insects)} species\n")
            for i, insect in enumerate(real_insects, 1):
                name  = insect.get("common_name", "Unidentified insect")
                sci   = insect.get("scientific_name") or "Species unknown"
                cnt   = insect.get("count", 1)
                hab   = insect.get("environment") or "Habitat not determined"
                note  = insect.get("note") or "Wasps and bees are vital to our ecosystem"
                emoji = "🐝" if not insect.get("is_wasp") else "🪲"
                lines.append(f"**{i}. {emoji} {name}** *({sci})*")
                lines.append(f"   🔢 Count: {cnt}")
                lines.append(f"   🏡 Habitat: {hab}")
                lines.append(f"   💡 Tip: {note}")
                lines.append("")
        else:
            lines.append("**Insects detected:** None found in this image\n")

        real_plants = [p for p in plants if p.get("common_name") not in ("No plant detected", "")]
        if real_plants:
            lines.append(f"**Plants detected:** {len(real_plants)} species\n")
            for i, plant in enumerate(real_plants, 1):
                name = plant.get("common_name", "Unknown plant")
                sci  = plant.get("scientific_name") or ""
                val  = plant.get("pollinator_value") or "Provides habitat for pollinators"
                lines.append(f"**{i}. {name}**" + (f" *({sci})*" if sci else ""))
                lines.append(f"   🌸 Pollinator value: {val}")
                lines.append("")
        else:
            lines.append("**Plants detected:** None found in this image\n")

        lines.append("---")
        lines.append(explanation)
        return jsonify({"reply": "\n".join(lines), "sources": []})

    if not user_message:
        return jsonify({"error": "No message or image provided."}), 400

    try:
        reply = call_ollama_chat([
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user",   "content": user_message}
        ])
        return jsonify({"reply": reply, "sources": []})
    except Exception as e:
        return jsonify({"reply": "Could not reach Ollama: " + str(e), "sources": []}), 503

# health route checks the connectivity and status of the Ollama server and the availability of the required models (LLaVA for vision and LLaMA for chat). It also checks if the PlantNet API key is configured. This allows the frontend to display accurate status information about the backend services and provide guidance on how to resolve any issues, such as missing models or API keys.
@app.route("/health", methods=["GET"])
def health():
    ollama_ok = llava_ok = llama_ok = False
    try:
        r = requests.get(OLLAMA_BASE + "/api/tags", timeout=3)
        if r.status_code == 200:
            ollama_ok = True
            names     = [m.get("name", "") for m in r.json().get("models", [])]
            llava_ok  = any("llava"    in n for n in names)
            llama_ok  = any("llama3.2" in n for n in names)
    except Exception as e:
        print("[health error]", e)

    return jsonify({
        "ollama":   "ok"      if ollama_ok   else "offline",
        "llava":    "ok"      if llava_ok    else "missing — run: ollama pull llava",
        "llama3":   "ok"      if llama_ok    else "missing — run: ollama pull llama3.2:1b",
        "plantnet": "enabled" if PLANTNET_API_KEY else "disabled — add API key",
    })

# the main entry point of the application starts the Flask server and also initiates a background thread to warm up the LLaVA model in Ollama. This is done by sending a simple request to the vision endpoint, which loads the model into memory and reduces latency for the first user request that requires image processing. The server runs in debug mode on port 5000, and it prints out the status of the models and PlantNet integration on startup for easy troubleshooting.
if __name__ == "__main__":
    print("BeeGPT running on http://localhost:5000")
    print("  Chat model   :", CHAT_MODEL)
    print("  Vision model :", VISION_MODEL)
    print("  PlantNet     :", "enabled" if PLANTNET_API_KEY else "disabled")

    def warmup_ollama():
        try:
            requests.post(
                OLLAMA_BASE + "/api/generate",
                json={"model": VISION_MODEL, "prompt": "hi", "stream": False},
                timeout=60
            )
            print("[warmup] LLaVA loaded into memory")
        except Exception:
            pass

    threading.Thread(target=warmup_ollama, daemon=True).start()
    app.run(debug=True, port=5000)
