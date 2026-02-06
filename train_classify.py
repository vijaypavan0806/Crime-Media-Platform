import json, re, nltk, pandas as pd, joblib
from sklearn.pipeline import Pipeline, FeatureUnion
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.svm import LinearSVC
from sklearn.naive_bayes import MultinomialNB
from sklearn.ensemble import VotingClassifier
from sklearn.metrics import classification_report, accuracy_score
from nltk.corpus import stopwords
from nltk.stem import WordNetLemmatizer

# ============== INITIAL SETUP ==============
nltk.download("stopwords")
nltk.download("wordnet")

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

# ============== EXPANDED ACT KEYWORDS (50+ PER ACT) ==============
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

# ============== FAST CONTEXT (optimized for 29k samples) ==============
def fast_context(text: str) -> str:
    t = text.lower()
    for act, kws in act_keywords.items():
        for kw in kws:
            if kw in t:
                return f"{text} {act}"
    return text

# ============== LOAD DATA ==============
with open("classify_prompt_dataset.json", "r", encoding="utf-8") as f:
    data = json.load(f)
df = pd.DataFrame(data)

print("Loaded:", df.shape, "samples")
print(df["label"].value_counts())

df["clean_query"] = df["prompt"].apply(clean_text)
df["enhanced_query"] = df["clean_query"].apply(fast_context)

X_train, y_train = df["enhanced_query"], df["label"]
X_test, y_test = df["enhanced_query"], df["label"]

# ============== TF-IDF + ENSEMBLE ==============
word_tfidf = TfidfVectorizer(
    analyzer='word',
    ngram_range=(1,3),
    max_features=20000,
    sublinear_tf=True,
    min_df=2,
    max_df=0.9
)
char_tfidf = TfidfVectorizer(
    analyzer='char_wb',
    ngram_range=(3,5),
    max_features=8000
)
tfidf_combined = FeatureUnion([('word', word_tfidf), ('char', char_tfidf)])

clf1 = LogisticRegression(max_iter=300, solver='saga', n_jobs=-1)
clf2 = LinearSVC(C=1.2)
clf3 = MultinomialNB()

ensemble = VotingClassifier(
    estimators=[('lr', clf1), ('svm', clf2), ('nb', clf3)],
    voting='hard'
)

model = Pipeline([
    ("tfidf", tfidf_combined),
    ("voting", ensemble)
])

# ============== TRAINING ==============
print("\n🚀 Training the optimized model (29k dataset)...")
model.fit(X_train, y_train)
print("✅ Training complete!")

# ============== EVALUATION ==============
preds = model.predict(X_test)
print("\n📊 Evaluation Results (trained+tested on same data):")
print(classification_report(y_test, preds))
print("Accuracy:", round(accuracy_score(y_test, preds) * 100, 2), "%")

joblib.dump(model, "legal_classifier_ensemble.joblib")
print("\n💾 Model saved as 'legal_classifier_fast_ultimate.joblib'")

# ============== SAMPLE PREDICTIONS ==============
sample_queries = [
    "will tax be collected on the donations"
]
print("\n🔍 Sample Predictions:")
for q in sample_queries:
    cleaned = clean_text(q)
    enhanced = fast_context(cleaned)
    print(f"{q} → {model.predict([enhanced])[0]}")
