const SYMPTOM_KEYWORDS = ['fever', 'cough', 'pain', 'headache', 'vomiting', 'nausea', 'fatigue', 'dizziness', 'breathlessness', 'chest pain'];
const DIAGNOSIS_KEYWORDS = ['diabetes', 'hypertension', 'asthma', 'infection', 'migraine', 'anemia', 'arthritis'];
const PLAN_KEYWORDS = ['monitor', 'follow up', 'review', 'admit', 'discharge', 'lab', 'scan', 'prescribe'];

function extractMatches(text, keywords) {
  const lower = text.toLowerCase();
  return keywords.filter((keyword) => lower.includes(keyword));
}

export function runConsultationNlp(transcript) {
  const normalized = transcript.trim();
  if (!normalized) {
    return {
      sentences: [],
      symptoms: [],
      diagnoses: [],
      plans: [],
      confidence: '0%'
    };
  }

  const sentences = normalized
    .split(/[.?!]/)
    .map((item) => item.trim())
    .filter(Boolean);

  const symptoms = extractMatches(normalized, SYMPTOM_KEYWORDS);
  const diagnoses = extractMatches(normalized, DIAGNOSIS_KEYWORDS);
  const plans = extractMatches(normalized, PLAN_KEYWORDS);

  const confidenceScore = Math.min(95, 45 + symptoms.length * 10 + diagnoses.length * 12 + plans.length * 8);

  return {
    sentences,
    symptoms,
    diagnoses,
    plans,
    confidence: `${confidenceScore}%`
  };
}
