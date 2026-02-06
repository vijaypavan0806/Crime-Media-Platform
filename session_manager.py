import os
import re
import joblib
import numpy as np
from pymongo import MongoClient
from sklearn.feature_extraction.text import TfidfVectorizer, CountVectorizer
from sklearn.metrics.pairwise import cosine_similarity
from rapidfuzz.fuzz import token_set_ratio
import nltk
from nltk.corpus import stopwords
from nltk.stem import WordNetLemmatizer

# ========== LOAD NLTK RESOURCES ==========
nltk.download("stopwords", quiet=True)
nltk.download("wordnet", quiet=True)

# ===== CONFIG =====
MODEL_PATH = "legal_classifier_ensemble.joblib"
MONGO_URI = os.getenv("MONGO_URI", "mongodb://localhost:27017/")
DB_NAME = "stand_for_right"

CLASS_NAMES = [
    "indian_penal_code",
    "code_of_criminal_procedure",
    "constitution_of_india",
    "companies_act",
    "income_tax_act",
    "indian_evidence_act",
    "information_technology_act",
    "consumer_protection_act",
    "right_to_information_act",
    "environment_protection_act"
]

WEIGHTS = {"tfidf": 0.5, "ngram": 0.2, "fuzzy": 0.3}

# ===== PREPROCESSING =====
stop_words = set(stopwords.words("english"))
lemmatizer = WordNetLemmatizer()

important_terms = {
    "court","law","act","section","police","crime","evidence","rights",
    "company","tax","environment","information","consumer","constitution",
    "case","justice","complaint","proof","petition","application"
}

def clean_text(text):
    text = text.lower()
    text = re.sub(r"http\S+|www\S+", " ", text)
    text = re.sub(r"[^a-z\s]", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    tokens = [
        lemmatizer.lemmatize(w)
        for w in text.split()
        if (w not in stop_words or w in important_terms)
    ]
    return " ".join(tokens)

# ===== ACT KEYWORDS =====
act_keywords = {
    "indian_penal_code": [
        "murder","theft","assault","robbery","rape","kidnapping","criminal","homicide",
        "forgery","cheating","manslaughter","harassment","culpable homicide",
        "criminal intimidation","hurt","trespass","dowry death","public servant",
        "extortion","bribery","attempt to murder","molestation","sexual assault",
        "criminal conspiracy","illegal confinement","grievous hurt","mischief",
        "abetment","defamation","rioting","sedition","false evidence","cheating by personation",
        "dowry","domestic violence","criminal breach of trust","threatening",
        "house trespass","intent to outrage modesty","voluntarily causing hurt"
    ],
    "code_of_criminal_procedure": [
        "fir","arrest","bail","trial","charge sheet","investigation","custody","magistrate",
        "warrant","summons","remand","court procedure","cognizable offence","non cognizable",
        "criminal case","complaint filing","judicial custody","cross examination",
        "evidence recording","appeal","retrial","revision","case diary","section 482",
        "anticipatory bail","police report","discharge","acquittal","framing of charge",
        "session court","chief judicial magistrate","committal","judicial process",
        "cognizance","default bail","compounding offence"
    ],
    "constitution_of_india": [
        "fundamental rights","directive principles","preamble","citizenship","equality",
        "freedom","amendment","secularism","democracy","parliament","legislature",
        "supreme court","executive","judiciary","writ petition","right to equality",
        "constitutional remedy","fundamental duty","governor","president","article 21",
        "right to life","right to education","public interest litigation","federal structure",
        "union list","state list","separation of powers","constitutionality",
        "judicial review","emergency provisions","elections","fundamental structure doctrine",
        "reservation policy","fundamental right violation"
    ],
    "companies_act": [
        "shareholder","director","board meeting","audit","balance sheet","annual return",
        "memorandum","articles of association","company registration","corporate governance",
        "merger","liquidation","dividend","corporate fraud","winding up","minority shareholders",
        "prospectus","company secretary","registered office","roc filing","director disqualification",
        "share capital","agm","egm","board resolution","auditor","statutory audit","csr",
        "mca filing","company incorporation","private limited","public limited","startup registration",
        "director identification number","appointment of auditor"
    ],
    "income_tax_act": [
        "income","tax","deduction","refund","assessment","filing return","tds","capital gains",
        "exemption","rebate","pan card","audit report","advance tax","income from salary",
        "house property","self assessment","business income","interest","penalty","scrutiny notice",
        "income tax officer","tax evasion","income declaration","itr form","gross total income",
        "80c","section 24","tax audit","notice under section","income tax refund","income tax portal"
    ],
    "indian_evidence_act": [
        "proof","documentary evidence","oral evidence","cross examination","burden of proof",
        "expert opinion","witness","admissibility","confession","dying declaration",
        "secondary evidence","primary evidence","hostile witness","presumption","relevancy",
        "fact in issue","examination in chief","testimony","statement","oath","document",
        "electronic evidence","circumstantial evidence","corroboration","exhibit",
        "direct evidence","indirect evidence","evidence act","forensic","fingerprint evidence"
    ],
    "information_technology_act": [
        "cybercrime","hacking","data breach","phishing","malware","online fraud","identity theft",
        "social media","unauthorized access","computer system","digital signature",
        "electronic evidence","cyber security","email spoofing","e commerce","encryption",
        "information security","privacy","defamation online","it rules","cyber law","internet",
        "facebook","instagram","otp fraud","cyber police","ransomware","server hacking",
        "website hack","online banking fraud"
    ],
    "consumer_protection_act": [
        "consumer","complaint","refund","defect","deficiency","service","unfair trade",
        "compensation","consumer forum","district commission","appeal","seller","buyer",
        "warranty","guarantee","product liability","misleading advertisement","food safety",
        "retail store","goods delivery","faulty product","insurance claim","medical negligence",
        "online shopping","defective goods","refund not received","false claim",
        "e commerce complaint","refund delay","hotel service complaint"
    ],
    "right_to_information_act": [
        "information","transparency","public authority","application","rti","appeal","pension details",
        "government record","file status","citizen right","exemption","disclosure",
        "central information commission","state information commission","officer",
        "public servant","time limit","information denied","applicant","government office",
        "department","rti application","rti appeal","pension","government data","delay in response"
    ],
    "environment_protection_act": [
        "pollution","environment","air quality","water pollution","hazardous waste","forest","wildlife",
        "ecology","industrial emission","waste management","greenhouse gas","climate","environmental clearance",
        "solid waste","factory discharge","environmental impact assessment","plastic ban","noise pollution",
        "biodiversity","deforestation","river pollution","toxic gas","industrial waste","green tribunal",
        "environment ministry","wildlife conservation","ecological balance","forest cutting"
    ]
}

def fast_context(text: str) -> str:
    t = text.lower()
    for act, kws in act_keywords.items():
        for kw in kws:
            if kw in t:
                return f"{text} {act}"
    return text

# ===== LOAD MODEL =====
def load_model(path: str):
    return joblib.load(path)

# ===== PREDICT CLASS =====
def predict_class(model, query: str) -> str:
    cleaned = clean_text(query)
    enhanced = fast_context(cleaned)
    predicted = model.predict([enhanced])[0]
    print("Predicted Act:", predicted)
    return predicted

# ===== MONGO CONNECT =====
def connect_mongo():
    return MongoClient(MONGO_URI)

# ===== FIND BEST MATCH =====
def combine_doc_text(doc):
    return " ".join([
        str(doc.get("section_title", "")),
        str(doc.get("description", "")),
        str(doc.get("provisions", "")),
        str(doc.get("article_title", "")),
    ])

def compute_tfidf_scores(query, docs):
    vect = TfidfVectorizer(stop_words="english", ngram_range=(1, 3))
    doc_vecs = vect.fit_transform(docs)
    query_vec = vect.transform([query])
    return cosine_similarity(query_vec, doc_vecs)[0]

def compute_ngram_scores(query, docs, ngram_range=(3, 5)):
    vect = CountVectorizer(analyzer="char_wb", ngram_range=ngram_range)
    doc_vecs = vect.fit_transform(docs)
    query_vec = vect.transform([query])
    return cosine_similarity(query_vec, doc_vecs)[0]

def compute_fuzzy_scores(query, docs):
    return np.array([token_set_ratio(query, d) / 100.0 for d in docs])

def normalize(arr):
    if len(arr) == 0: return arr
    mn, mx = np.min(arr), np.max(arr)
    return np.ones_like(arr) if mx - mn < 1e-12 else (arr - mn) / (mx - mn)

def find_best_match(client, act_name, query):
    coll = client[DB_NAME][act_name]
    docs = list(coll.find({}, {
        "_id": 1, "name": 1, "chapter_number": 1, "chapter_no": 1,
        "chapter_title": 1, "section_number": 1, "section_no": 1,
        "section_title": 1, "description": 1, "provisions": 1, "punishment": 1,
    }))
    if not docs: return None
    texts = [combine_doc_text(d) for d in docs]

    tfidf = normalize(compute_tfidf_scores(query, texts))
    ngram = normalize(compute_ngram_scores(query, texts))
    fuzzy = normalize(compute_fuzzy_scores(query, texts))

    final_scores = (
        WEIGHTS["tfidf"] * tfidf +
        WEIGHTS["ngram"] * ngram +
        WEIGHTS["fuzzy"] * fuzzy
    )
    best_idx = int(np.argmax(final_scores))
    return docs[best_idx], final_scores[best_idx]

# ===== MAIN CHAT FUNCTION =====
import json

def chat(query):
    model = load_model(MODEL_PATH)
    client = connect_mongo()
    predicted_act = predict_class(model, query)
    result, score = find_best_match(client, predicted_act, query)

    if not result:
        return json.dumps({
            "act": predicted_act,
            "chapter_no": None,
            "chapter_title": None,
            "section_no": None,
            "section_title": None,
            "description": None,
            "provisions": None,
            "punishment": None,
            "explanation": "Sorry, no relevant section found."
        }, indent=4)

    # ===== Extract Fields =====
    name = result.get("name", predicted_act.replace("_", " ").title())
    section_no = result.get("section_number") or result.get("section_no", "")
    chapter_no = result.get("chapter_number") or result.get("chapter_no", "")
    chapter_title = result.get("chapter_title", "")
    section_title = result.get("section_title", "")
    description = result.get("description", "")
    provisions = result.get("provisions", "")
    punishment = result.get("punishment", "")

    explanation = (
        f"As per the provisions under {name}, this situation relates to the matter discussed above. "
        "The law emphasizes that such acts must be handled according to the stated section and procedures."
    )

    print(f"✅ Final Act: {predicted_act}")

    # ===== JSON Output =====
    return json.dumps({
        "act": predicted_act,
        "chapter_no": chapter_no,
        "chapter_title": chapter_title,
        "section_no": section_no,
        "section_title": section_title,
        "description": description,
        "provisions": provisions,
        "punishment": punishment,
        "explanation": explanation
    }, indent=4)


if __name__ == "__main__":
    print(chat("a factory releasing full smoke near my house that create the pollution"))
