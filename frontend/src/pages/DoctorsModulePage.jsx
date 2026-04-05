import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { jsPDF } from 'jspdf';
import SectionCard from '../components/common/SectionCard';
import DataTable from '../components/common/DataTable';
import { useEhr } from '../context/EhrContext';
import generatedDrugSafetyData from '../data/drugSafetyGenerated.json';
import { runConsultationNlp } from '../utils/consultationNlp';
import { fetchModelMedicines, scanDrugInteractions } from '../services/ehrApi';

const COMMON_MEDICINE_ALIASES = {
  lipitor: ['atorvastatin'],
  aspirin: ['acetylsalicylic acid'],
  ecosprin: ['acetylsalicylic acid'],
  asa: ['acetylsalicylic acid']
};

const DoctorsModulePage = () => {
  const {
    state,
    summaries,
    addConsultation,
    assignPatientToLab,
    approvePrescription,
    addPrescription,
    analyzePrescription,
    analyzePrescriptionFromVoice
  } = useEhr();
  const [selectedMrn, setSelectedMrn] = useState('');
  const [transcript, setTranscript] = useState('');
  const [uploadedTranscript, setUploadedTranscript] = useState('');
  const [isListening, setIsListening] = useState(false);
  const [isSpeechSupported, setIsSpeechSupported] = useState(true);
  const [prescriptionItems, setPrescriptionItems] = useState([]);
  const [prescriptionDelivery, setPrescriptionDelivery] = useState({ mode: 'Direct', roomBed: '' });
  const [pharmacyNote, setPharmacyNote] = useState('');
  const [flowError, setFlowError] = useState('');
  const [assignmentForm, setAssignmentForm] = useState({
    mrn: state.patients[0]?.mrn || '',
    test: 'CBC + ESR',
    priority: 'High',
    notes: '',
    requiresAdmission: false,
    recommendedWard: 'Normal Ward'
  });
  const [audioFileName, setAudioFileName] = useState('');
  const [audioUrl, setAudioUrl] = useState('');
  const [llmSummary, setLlmSummary] = useState('');
  const [llmError, setLlmError] = useState('');
  const [isLlmLoading, setIsLlmLoading] = useState(false);
  const [backendPreview, setBackendPreview] = useState(null);
  const [backendPreviewError, setBackendPreviewError] = useState('');
  const [isBackendPreviewLoading, setIsBackendPreviewLoading] = useState(false);
  const [medicineOptions, setMedicineOptions] = useState([]);
  const [isMedicineCatalogLoading, setIsMedicineCatalogLoading] = useState(false);
  const [medicineCatalogError, setMedicineCatalogError] = useState('');
  const [graphSeverityFilter, setGraphSeverityFilter] = useState('All');
  const recognitionRef = useRef(null);
  const consultationRef = useRef(null);
  const prescriptionRef = useRef(null);

  const summary = summaries.doctor;
  const templates = state.doctorTemplates;
  const doctorName = 'Dr. Live Console';
  const hasConsultation = state.consultations.some((item) => item.mrn === selectedMrn);
  const effectiveTranscript = transcript.trim() || uploadedTranscript.trim();

  const normalizeNetworkError = useCallback((error, fallbackMessage) => {
    const message = String(error?.message || '').trim();
    if (!message) {
      return fallbackMessage;
    }
    const lowered = message.toLowerCase();
    if (lowered.startsWith('unable to reach backend at') || lowered.includes('/ml/medicines')) {
      return fallbackMessage;
    }
    if (lowered === 'failed to fetch' || lowered.includes('networkerror') || lowered.includes('network request failed')) {
      return `${fallbackMessage} Check network connectivity, API URL, and CORS settings.`;
    }
    return message;
  }, []);

  useEffect(() => {
    if (!selectedMrn) {
      return;
    }
    setAssignmentForm((prev) => ({ ...prev, mrn: selectedMrn }));
  }, [selectedMrn]);

  const normalizeDrugKey = useCallback((value) => {
    const text = String(value || '').trim().toLowerCase();
    if (!text) {
      return '';
    }
    return text
      .replace(/\(.*?\)/g, ' ')
      .replace(/[^a-z0-9\s-]/g, ' ')
      .replace(/\s+/g, ' ')
      .trim();
  }, []);

  const medicineByKey = useMemo(() => {
    const map = new Map();
    medicineOptions.forEach((name) => {
      const normalized = normalizeDrugKey(name);
      if (normalized && !map.has(normalized)) {
        map.set(normalized, name);
      }
    });
    return map;
  }, [medicineOptions, normalizeDrugKey]);

  const localMedicineFallback = useMemo(
    () => Array.from(new Set((generatedDrugSafetyData?.drugbank || [])
      .map((item) => String(item?.name || '').trim())
      .filter(Boolean)))
      .sort((a, b) => a.localeCompare(b)),
    []
  );

  const medicineHeadTokenMap = useMemo(() => {
    const firstTokenToCandidate = new Map();

    medicineByKey.forEach((canonical, key) => {
      const token = key.split(' ')[0];
      if (!token) {
        return;
      }
      if (!firstTokenToCandidate.has(token)) {
        firstTokenToCandidate.set(token, canonical);
        return;
      }
      if (firstTokenToCandidate.get(token) !== canonical) {
        firstTokenToCandidate.set(token, null);
      }
    });

    const uniqueHeadTokens = new Map();
    firstTokenToCandidate.forEach((canonical, token) => {
      if (canonical) {
        uniqueHeadTokens.set(token, canonical);
      }
    });

    return uniqueHeadTokens;
  }, [medicineByKey]);

  const resolveKnownMedicine = useCallback(
    (value) => {
      const normalized = normalizeDrugKey(value);
      if (!normalized) {
        return '';
      }

      const direct = medicineByKey.get(normalized);
      if (direct) {
        return direct;
      }

      const firstToken = normalized.split(' ')[0] || '';
      const aliasCandidates = [
        ...(COMMON_MEDICINE_ALIASES[normalized] || []),
        ...(COMMON_MEDICINE_ALIASES[firstToken] || [])
      ];
      for (const alias of aliasCandidates) {
        const mapped = medicineByKey.get(normalizeDrugKey(alias));
        if (mapped) {
          return mapped;
        }
      }

      const headToken = normalized.split(' ')[0];
      if (headToken) {
        const headMatch = medicineHeadTokenMap.get(headToken);
        if (headMatch) {
          return headMatch;
        }
      }

      return '';
    },
    [medicineByKey, medicineHeadTokenMap, normalizeDrugKey]
  );

  const isKnownMedicine = useCallback(
    (value) => Boolean(resolveKnownMedicine(value)),
    [resolveKnownMedicine]
  );

  const coerceToKnownMedicine = useCallback(
    (value) => resolveKnownMedicine(value) || String(value || '').trim(),
    [resolveKnownMedicine]
  );

  const unknownPrescriptionDrugs = useMemo(() => {
    const uniques = new Set();
    prescriptionItems.forEach((item) => {
      const name = String(item.drug || '').trim();
      if (name && !isKnownMedicine(name)) {
        uniques.add(name);
      }
    });
    return Array.from(uniques);
  }, [prescriptionItems, isKnownMedicine]);

  useEffect(() => {
    let cancelled = false;
    setIsMedicineCatalogLoading(true);
    setMedicineCatalogError('');

    fetchModelMedicines()
      .then((response) => {
        if (cancelled) {
          return;
        }
        const medicines = Array.isArray(response?.medicines) ? response.medicines : [];
        const uniqueSorted = Array.from(new Set(medicines.map((item) => String(item || '').trim()).filter(Boolean)))
          .sort((a, b) => a.localeCompare(b));
        if (uniqueSorted.length) {
          setMedicineOptions(uniqueSorted);
          setMedicineCatalogError('');
          return;
        }

        setMedicineOptions(localMedicineFallback);
        setMedicineCatalogError('Backend medicine list is empty. Using local medicine catalog fallback.');
      })
      .catch((error) => {
        if (cancelled) {
          return;
        }
        setMedicineOptions(localMedicineFallback);
        setMedicineCatalogError(
          normalizeNetworkError(error, 'Backend medicine list unavailable. Using local medicine catalog fallback.')
        );
      })
      .finally(() => {
        if (!cancelled) {
          setIsMedicineCatalogLoading(false);
        }
      });

    return () => {
      cancelled = true;
    };
  }, [localMedicineFallback, normalizeNetworkError]);

  const requestLlmAudioSummary = async (file, transcriptOverride = '') => {
    setLlmError('');
    setIsLlmLoading(true);

    try {
      const apiKey = process.env.REACT_APP_GROQ_API_KEY || process.env.REACT_APP_LLM_API_KEY;
      const apiUrl = process.env.REACT_APP_GROQ_API_URL || process.env.REACT_APP_LLM_API_URL || 'https://api.groq.com/openai/v1/chat/completions';
      const model = process.env.REACT_APP_GROQ_MODEL || process.env.REACT_APP_LLM_MODEL || 'llama-3.1-8b-instant';
      const transcriptSource = (transcriptOverride || effectiveTranscript || uploadedTranscript || '').trim();

      if (!transcriptSource) {
        setLlmError('No transcript available. Add audio transcript text first to generate a strict summary.');
        setLlmSummary('');
        return;
      }

      if (!apiKey) {
        const fallbackNlp = runConsultationNlp(transcriptSource);
        const fallback = [
          'Strict transcript-only fallback summary:',
          `Symptoms: ${fallbackNlp.symptoms.join(', ') || 'None detected'}`,
          `Diagnoses: ${fallbackNlp.diagnoses.join(', ') || 'None detected'}`,
          `Plan: ${fallbackNlp.plans.join(', ') || 'No clear plan terms'}`,
          'Groq/LLM key not configured. Local transcript parser fallback used.'
        ].join('\n');
        setLlmSummary(fallback);
        return;
      }

      const payload = {
        model,
        messages: [
          {
            role: 'system',
            content:
              'You are a strict clinical summarizer. Use only the exact facts explicitly present in the transcript text. Do not infer, do not add medical assumptions, and do not use external knowledge. If an item is not explicitly stated, output "Not mentioned in audio". Return concise bullets for: symptoms, diagnosis hints, recommended tests, medicines with dose/timing, and safety cautions.'
          },
          {
            role: 'user',
            content: `Transcript text from audio:\n${transcriptSource}`
          }
        ],
        temperature: 0
      };

      const response = await fetch(apiUrl, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          Authorization: `Bearer ${apiKey}`
        },
        body: JSON.stringify(payload)
      });

      if (!response.ok) {
        throw new Error(`LLM request failed (${response.status})`);
      }

      const json = await response.json();
      const content =
        json?.choices?.[0]?.message?.content ||
        json?.output?.[0]?.content?.[0]?.text ||
        'No LLM summary returned.';
      setLlmSummary(content);
    } catch (error) {
      setLlmError(normalizeNetworkError(error, 'Unable to process audio with LLM.'));
    } finally {
      setIsLlmLoading(false);
    }
  };

  const transcribeUploadedAudio = async (file) => {
    const apiKey = process.env.REACT_APP_GROQ_API_KEY || process.env.REACT_APP_LLM_API_KEY;
    const sttApiUrl = process.env.REACT_APP_GROQ_STT_API_URL || 'https://api.groq.com/openai/v1/audio/transcriptions';
    const sttModel = process.env.REACT_APP_GROQ_STT_MODEL || 'whisper-large-v3-turbo';

    if (!apiKey) {
      throw new Error('Missing API key for audio transcription');
    }

    const formData = new FormData();
    formData.append('file', file);
    formData.append('model', sttModel);
    formData.append('response_format', 'json');
    formData.append('temperature', '0');

    let response;
    try {
      response = await fetch(sttApiUrl, {
        method: 'POST',
        headers: {
          Authorization: `Bearer ${apiKey}`
        },
        body: formData
      });
    } catch (error) {
      throw new Error(normalizeNetworkError(error, 'Unable to transcribe uploaded audio.'));
    }

    if (!response.ok) {
      throw new Error(`Transcription failed (${response.status})`);
    }

    const json = await response.json();
    return (json?.text || '').trim();
  };

  const nlp = useMemo(() => runConsultationNlp(effectiveTranscript), [effectiveTranscript]);

  const generatedSummary = useMemo(() => {
    if (!effectiveTranscript.trim()) {
      return '';
    }

    const importantSentences = nlp.sentences.slice(0, 4);

    return [
      `Symptoms: ${nlp.symptoms.join(', ') || 'Not explicitly captured'}`,
      `Probable diagnoses: ${nlp.diagnoses.join(', ') || 'Not explicitly captured'}`,
      `Plan hints: ${nlp.plans.join(', ') || 'Review manually'}`,
      '',
      ...importantSentences.map((sentence, index) => `${index + 1}. ${sentence}`),
      '',
      'Clinical Plan: Complete assigned labs, re-check interaction alerts, and finalize signed prescription.'
    ].join('\n');
  }, [effectiveTranscript, nlp]);

  const detailedLlReport = useMemo(() => {
    const patient = state.patients.find((item) => item.mrn === selectedMrn);
    const profile = state.patientProfiles[selectedMrn] || { allergies: [], medications: [], pastRecords: [] };
    const approvedPrescription = state.prescriptions.filter((item) => item.mrn === selectedMrn && item.status === 'APPROVED');
    const labOrders = state.labOrders.filter((item) => item.mrn === selectedMrn);
    const labReports = state.labReports.filter((item) => item.mrn === selectedMrn);

    const bullets = [
      `Patient: ${patient?.full_name || '-'} (${selectedMrn})`,
      `Symptoms extracted: ${nlp.symptoms.join(', ') || 'None detected'}`,
      `Diagnosis clues: ${nlp.diagnoses.join(', ') || 'None detected'}`,
      `Plan entities: ${nlp.plans.join(', ') || 'None detected'}`,
      `Allergies: ${profile.allergies.join(', ') || 'None listed'}`,
      `Current meds from portal: ${profile.medications.join(', ') || 'None listed'}`,
      `Approved prescriptions: ${approvedPrescription.length}`,
      `Pending lab orders: ${labOrders.length}`,
      `Lab reports received: ${labReports.length}`
    ];

    approvedPrescription.forEach((rx) => {
      const interactionLevel = rx.interactions.map((item) => item.level).join(', ') || 'No major interaction in local DDInter subset';
      const scheduleText = (rx.schedule || [])
        .map((item) => `${item.drug}: ${item.when} (${item.food}) for ${item.days} day(s)`)
        .join('; ');
      bullets.push(`Prescription ${rx.id}: ${scheduleText || 'No schedule set'} | Interactions: ${interactionLevel}`);
    });

    if (!effectiveTranscript.trim()) {
      bullets.push('No voice transcript captured; report generated from current chart and prescriptions.');
    }

    return bullets;
  }, [effectiveTranscript, nlp, selectedMrn, state.labOrders, state.labReports, state.patientProfiles, state.patients, state.prescriptions]);

  const toggleVoiceCapture = () => {
    const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SpeechRecognition) {
      setIsSpeechSupported(false);
      return;
    }

    if (isListening && recognitionRef.current) {
      recognitionRef.current.stop();
      setIsListening(false);
      return;
    }

    const recognition = new SpeechRecognition();
    recognition.continuous = true;
    recognition.interimResults = true;
    recognition.lang = 'en-IN';

    recognition.onresult = (event) => {
      const finalPieces = [];
      const interimPieces = [];
      for (let i = event.resultIndex; i < event.results.length; i += 1) {
        const chunk = event.results[i][0].transcript;
        if (event.results[i].isFinal) {
          finalPieces.push(chunk);
        } else {
          interimPieces.push(chunk);
        }
      }

      const merged = [...finalPieces, ...interimPieces].join(' ').trim();
      if (merged) {
        setTranscript((prev) => `${prev} ${merged}`.replace(/\s+/g, ' ').trim());
      }
    };

    recognition.onend = () => {
      setIsListening(false);
      const capturedTranscript = transcript.trim();
      if (capturedTranscript) {
        requestLlmAudioSummary({ name: 'voice-capture' }, capturedTranscript);
      }
    };

    recognition.onerror = () => {
      setIsListening(false);
    };

    recognitionRef.current = recognition;
    recognition.start();
    setIsListening(true);
  };

  const saveConsultation = () => {
    if (!selectedMrn || !generatedSummary) {
      return;
    }

    addConsultation({
      id: `CONS-${Date.now()}`,
      mrn: selectedMrn,
      summary: generatedSummary,
      llReport: detailedLlReport,
      transcript: effectiveTranscript,
      nlp,
      createdAt: new Date().toISOString()
    });
  };

  const generateLlmFromCurrentTranscript = () => {
    setFlowError('');
    const sourceText = (effectiveTranscript || '').trim();
    if (!sourceText) {
      setFlowError('Add transcript text first, then generate LLM details.');
      return;
    }
    requestLlmAudioSummary({ name: 'manual-transcript' }, sourceText);
  };

  const parseMedicationInstruction = (detailText) => {
    const detail = String(detailText || '').trim();
    const lower = detail.toLowerCase();
    const isCancelled = /\b(cancelled|canceled|stop(?:ped)?|discontinue(?:d)?|hold|withhold|omit)\b/i.test(lower);
    const noChange = /\b(no change|unchanged|as before|continue)\b/i.test(lower);

    const food = /\b(before food|empty stomach)\b/i.test(lower)
      ? 'Before Food'
      : /\b(after food|with food)\b/i.test(lower)
        ? 'After Food'
        : 'After Food';

    const timeBasedMatch = lower.match(/(\d+)\s*(?:x|times?)\s*(?:\/?|per)?\s*day\b/i);
    const mentionedSlots = {
      morning: /\bmorning\b/i.test(lower),
      afternoon: /\bafternoon\b/i.test(lower),
      evening: /\bevening\b/i.test(lower),
      night: /\bnight\b/i.test(lower)
    };

    let timingType = 'dayparts';
    let timesPerDay = 1;
    let timeSlots = { morning: true, afternoon: false, evening: false, night: false };

    if (timeBasedMatch) {
      timingType = 'time-based';
      timesPerDay = Math.max(1, Number(timeBasedMatch[1]) || 1);
    } else if (Object.values(mentionedSlots).some(Boolean)) {
      timeSlots = mentionedSlots;
    }

    const dayPartLabels = [];
    if (timeSlots.morning) dayPartLabels.push('Morning');
    if (timeSlots.afternoon) dayPartLabels.push('Afternoon');
    if (timeSlots.evening) dayPartLabels.push('Evening');
    if (timeSlots.night) dayPartLabels.push('Night');

    const when = timingType === 'time-based' ? `${timesPerDay}x/day` : (dayPartLabels.join(', ') || 'Morning');
    const dayMatch = lower.match(/(\d+)\s*day(?:s)?\b/i);
    const days = dayMatch ? Math.max(1, Number(dayMatch[1]) || 1) : 5;

    const notes = [];
    if (noChange) {
      notes.push('No change in dose/timing per audio.');
    }
    if (/\btomorrow\b/i.test(lower)) {
      notes.push('Start from tomorrow.');
    }
    if (detail) {
      notes.push(`Audio: ${detail}`);
    }

    return {
      isCancelled,
      timingType,
      timesPerDay,
      timeSlots,
      when,
      food,
      days,
      note: notes.join(' ').trim()
    };
  };

  const parseMedicationDraftsFromAudio = (sourceText) => {
    const source = String(sourceText || '');
    const lines = source.split(/\r?\n/);
    const drafts = [];
    const seen = new Set();
    let inMedicineSection = false;

    lines.forEach((rawLine) => {
      const line = String(rawLine || '').trim();
      if (!line) {
        return;
      }

      const lowerLine = line.toLowerCase();
      if (lowerLine.includes('medicines with dose') || lowerLine.includes('medications with dose')) {
        inMedicineSection = true;
        return;
      }

      if (inMedicineSection && /^(\*\*.*\*\*|symptoms:|diagnosis|recommended tests|safety cautions)/i.test(line)) {
        inMedicineSection = false;
        return;
      }

      if (!inMedicineSection || !/^[-•*]/.test(line)) {
        return;
      }

      const noBullet = line.replace(/^[-•*]\s*/, '').trim().replace(/[;,]$/, '').trim();
      if (!noBullet || /^not mentioned in audio$/i.test(noBullet)) {
        return;
      }

      const match = noBullet.match(/^(.+?)(?:\(([^)]*)\))?$/);
      const rawDrugText = (match?.[1] || noBullet).trim();
      const detailText = (match?.[2] || '').trim();
      const parsed = parseDrugDraft(rawDrugText);

      const detailDoseMatch = detailText.match(/(\d+(?:\.\d+)?)\s*(mg|g|mcg|ml|l)\b/i);
      const dosageValue = parsed.dosageValue || (detailDoseMatch ? detailDoseMatch[1] : '');
      const dosageUnit = parsed.dosageUnit || (detailDoseMatch ? String(detailDoseMatch[2]).toLowerCase() : 'mg');

      const instruction = parseMedicationInstruction(detailText || noBullet);
      const dedupeKey = normalizeDrugKey(parsed.drug);
      if (!dedupeKey || seen.has(dedupeKey)) {
        return;
      }
      seen.add(dedupeKey);

      drafts.push({
        drug: parsed.drug,
        dosageValue,
        dosageUnit,
        detail: detailText,
        ...instruction
      });
    });

    return drafts;
  };

  const buildPrescriptionFromAudioDetails = async () => {
    setFlowError('');

    const sourceText = (llmSummary || effectiveTranscript || '').trim();
    if (!sourceText) {
      setFlowError('Capture/upload audio first so details can be used to prepare prescription.');
      return;
    }

    const sectionDrafts = parseMedicationDraftsFromAudio(sourceText);
    const fallbackDrafts = !sectionDrafts.length
      ? (analyzePrescriptionFromVoice(sourceText).parsed_drugs || []).map((drug) => {
          const parsed = parseDrugDraft(drug);
          return {
            drug: parsed.drug,
            dosageValue: parsed.dosageValue,
            dosageUnit: parsed.dosageUnit,
            detail: '',
            isCancelled: false,
            timingType: 'dayparts',
            timeSlots: { morning: true, afternoon: false, evening: false, night: false },
            timesPerDay: 1,
            when: 'Morning',
            food: 'After Food',
            days: 5,
            note: ''
          };
        })
      : [];

    const drafts = sectionDrafts.length ? sectionDrafts : fallbackDrafts;
    const activeDrafts = drafts.filter((item) => !item.isCancelled);
    const cancelledDrugs = drafts.filter((item) => item.isCancelled).map((item) => item.drug).filter(Boolean);

    if (!activeDrafts.length) {
      if (cancelledDrugs.length) {
        setFlowError(`All detected medicines were marked cancelled: ${cancelledDrugs.join(', ')}.`);
      } else {
        setFlowError('No medicines detected in audio details. Add medicines manually.');
      }
      setPrescriptionItems([]);
      return;
    }

    const backendResolvedByKey = new Map();
    try {
      const scanPayload = activeDrafts.map((item) => item.drug).filter(Boolean);
      if (scanPayload.length) {
        const backendScan = await scanDrugInteractions(scanPayload);
        (backendScan?.interaction_graph?.nodes || []).forEach((node) => {
          const labelKey = normalizeDrugKey(node?.label);
          if (!labelKey) {
            return;
          }
          backendResolvedByKey.set(labelKey, {
            canonical: String(node?.canonical || '').trim(),
            inModel: Boolean(node?.in_model_vocab)
          });
        });
      }
    } catch {
      // Ignore resolver failures; fallback to local matching and manual dropdown correction.
    }

    const nextItems = activeDrafts.map((draft, index) => {
      const parsed = parseDrugDraft(draft.drug);
      let resolvedDrug = coerceToKnownMedicine(parsed.drug);
      let hasKnownMatch = isKnownMedicine(resolvedDrug);

      if (!hasKnownMatch) {
        const resolved = backendResolvedByKey.get(normalizeDrugKey(parsed.drug));
        if (resolved?.inModel) {
          const canonicalFromBackend = coerceToKnownMedicine(resolved.canonical || parsed.drug);
          if (isKnownMedicine(canonicalFromBackend)) {
            resolvedDrug = canonicalFromBackend;
            hasKnownMatch = true;
          }
        }
      }

      const notes = [draft.note].filter(Boolean);
      if (!hasKnownMatch) {
        notes.push(`Audio detected: ${parsed.drug}. Please select exact medicine from dropdown.`);
      }

      return {
        id: `item-${Date.now()}-${index}`,
        drug: hasKnownMatch ? resolvedDrug : parsed.drug,
        dosageValue: parsed.dosageValue || draft.dosageValue || '',
        dosageUnit: parsed.dosageUnit || draft.dosageUnit || 'mg',
        timingType: draft.timingType || 'dayparts',
        timeSlots: draft.timeSlots || { morning: true, afternoon: false, evening: false, night: false },
        timesPerDay: draft.timesPerDay || 1,
        when: draft.when || 'Morning',
        food: draft.food || 'After Food',
        days: Number(draft.days) || 5,
        notes: notes.join(' ').trim()
      };
    });

    setPrescriptionItems(nextItems);

    if (cancelledDrugs.length) {
      setFlowError(`Skipped cancelled medicine(s): ${cancelledDrugs.join(', ')}.`);
    }
  };

  const addPrescriptionItem = () => {
    setPrescriptionItems((prev) => [
      ...prev,
      {
        id: `item-${Date.now()}`,
        drug: '',
        dosageValue: '',
        dosageUnit: 'mg',
        timingType: 'dayparts',
        timeSlots: { morning: true, afternoon: false, evening: false, night: false },
        timesPerDay: 1,
        when: 'Morning',
        food: 'After Food',
        days: 5,
        notes: ''
      }
    ]);
  };

  const updatePrescriptionItem = (id, key, value) => {
    const nextValue = key === 'drug' ? coerceToKnownMedicine(value) : value;
    setPrescriptionItems((prev) => prev.map((item) => (item.id === id ? { ...item, [key]: nextValue } : item)));
  };

  const removePrescriptionItem = (id) => {
    setPrescriptionItems((prev) => prev.filter((item) => item.id !== id));
  };

  const parseDrugDraft = (rawDrug) => {
    const text = String(rawDrug || '').trim();
    const match = text.match(/^(.*?)(?:\s+(\d+(?:\.\d+)?)\s*(mg|g|mcg|ml|l))?$/i);
    if (!match) {
      return { drug: text, dosageValue: '', dosageUnit: 'mg' };
    }
    return {
      drug: (match[1] || '').trim(),
      dosageValue: match[2] || '',
      dosageUnit: (match[3] || 'mg').toLowerCase()
    };
  };

  const perDoseToMg = useCallback((value, unit) => {
    const numeric = Number(value);
    if (!Number.isFinite(numeric) || numeric <= 0) {
      return null;
    }
    const normalizedUnit = String(unit || 'mg').toLowerCase();
    if (normalizedUnit === 'mg') {
      return numeric;
    }
    if (normalizedUnit === 'g') {
      return numeric * 1000;
    }
    if (normalizedUnit === 'mcg') {
      return numeric * 0.001;
    }
    return null;
  }, []);

  const getDailyFrequency = useCallback((item) => {
    if (item.timingType === 'time-based') {
      const times = Number(item.timesPerDay);
      return Number.isFinite(times) && times > 0 ? Math.round(times) : 1;
    }

    const slots = item.timeSlots || {};
    const count = ['morning', 'afternoon', 'evening', 'night'].filter((key) => Boolean(slots[key])).length;
    return count || 1;
  }, []);

  const getTimingLabel = useCallback((item) => {
    if (item.timingType === 'time-based') {
      return `${getDailyFrequency(item)}x/day`;
    }

    const slots = item.timeSlots || {};
    const labels = [];
    if (slots.morning) labels.push('Morning');
    if (slots.afternoon) labels.push('Afternoon');
    if (slots.evening) labels.push('Evening');
    if (slots.night) labels.push('Night');
    return labels.join(', ') || 'Morning';
  }, [getDailyFrequency]);

  const getDailyDoseMg = useCallback((item) => {
    const perDoseMg = perDoseToMg(item.dosageValue, item.dosageUnit);
    if (!perDoseMg) {
      return null;
    }
    return perDoseMg * getDailyFrequency(item);
  }, [getDailyFrequency, perDoseToMg]);

  const formatDrugForAnalysis = useCallback((item) => {
    const canonicalName = coerceToKnownMedicine(item.drug);
    const name = String(canonicalName || item.drug || '').trim();
    if (!name) {
      return '';
    }
    const dailyDoseMg = getDailyDoseMg(item);
    if (!dailyDoseMg) {
      return name;
    }
    return `${name} ${dailyDoseMg}mg`;
  }, [coerceToKnownMedicine, getDailyDoseMg]);

  const getRiskAssessment = useCallback((interactionResult) => {
    const levels = (interactionResult?.interactions || []).map((item) => String(item.level || '').toLowerCase());
    const hasOverdose = (interactionResult?.overdose_alerts || []).length > 0;
    const hasMajor = levels.includes('major');
    const hasModerate = levels.includes('moderate');

    const riskLabel = hasOverdose || hasMajor ? 'risky' : hasModerate ? 'moderate' : 'safe';

    return {
      riskLabel,
      interactionCount: (interactionResult?.interactions || []).length,
      overdoseCount: (interactionResult?.overdose_alerts || []).length
    };
  }, []);

  const modelPreview = useMemo(() => {
    const cleaned = prescriptionItems
      .map((item) => {
        const resolvedDrug = coerceToKnownMedicine(item.drug);
        return { ...item, drug: String(resolvedDrug || item.drug || '').trim() };
      })
      .filter((item) => item.drug && isKnownMedicine(item.drug));

    if (!cleaned.length) {
      return null;
    }

    const result = analyzePrescription(cleaned.map((item) => formatDrugForAnalysis(item)));
    const assessment = getRiskAssessment(result);

    return {
      ...result,
      ...assessment
    };
  }, [prescriptionItems, analyzePrescription, coerceToKnownMedicine, formatDrugForAnalysis, isKnownMedicine, getRiskAssessment]);

  const safetyPreview = useMemo(() => {
    if (backendPreview) {
      return {
        ...backendPreview,
        ...getRiskAssessment(backendPreview),
        source: 'backend'
      };
    }

    if (modelPreview) {
      return {
        ...modelPreview,
        source: 'local'
      };
    }

    return null;
  }, [backendPreview, modelPreview, getRiskAssessment]);

  const normalizeBackendScan = (scanData) => {
    const interactions = (scanData?.interactions || []).map((item) => ({
      drug_a: item.drug_a,
      drug_b: item.drug_b,
      level: item.severity || 'Moderate',
      severity: item.severity || 'Moderate',
      interaction_status: item.interaction_status || (item.severity === 'Safe' ? 'No Interaction' : 'Interacts'),
      interaction_level: item.interaction_level || (item.severity === 'Safe' ? 'None' : item.severity),
      risk_score: item.risk_score == null ? null : Number(item.risk_score),
      ml_probability: item.ml_probability == null ? null : Number(item.ml_probability),
      source_confidence: item.source_confidence == null ? null : Number(item.source_confidence),
      type: item.type || 'Model',
      ddinter_evidence: Boolean(item.ddinter_evidence),
      ddinter_level: item.ddinter_level || null,
      drugbank_evidence: Boolean(item.drugbank_evidence),
      description: item.description || ''
    }));

    const overdose_alerts = scanData?.overdose_alerts || [];

    return {
      interactions,
      overdose_alerts,
      unknown_drugs: scanData?.unknown_drugs || [],
      interaction_graph: scanData?.interaction_graph || { nodes: [], edges: [] },
      model: scanData?.model || 'backend-scan'
    };
  };

  const interactionGraphView = useMemo(() => {
    const graph = backendPreview?.interaction_graph;
    if (!graph?.nodes?.length) {
      return null;
    }

    const nodes = graph.nodes;
    const allEdges = graph.edges || [];
    const edges = graphSeverityFilter === 'All'
      ? allEdges
      : allEdges.filter((edge) => {
          const level = String(edge.interaction_level || edge.severity || '').toLowerCase();
          return level === graphSeverityFilter.toLowerCase();
        });
    const width = 920;
    const height = 420;
    const cx = width / 2;
    const cy = height / 2;
    const radius = Math.max(80, Math.min(160, 40 + nodes.length * 6));

    const positioned = nodes.map((node, index) => {
      const angle = (2 * Math.PI * index) / Math.max(nodes.length, 1);
      return {
        ...node,
        x: cx + radius * Math.cos(angle),
        y: cy + radius * Math.sin(angle)
      };
    });

    const nodeById = new Map(positioned.map((node) => [node.id, node]));
    const strokeForInteraction = (edge) => {
      const level = String(edge?.interaction_level || edge?.severity || '').toLowerCase();
      if (level === 'none' || level === 'safe') {
        return '#16a34a';
      }
      if (level === 'minor') {
        return '#eab308';
      }
      if (level === 'moderate' || level === 'moderator') {
        return '#f97316';
      }
      if (level === 'major') {
        return '#b42318';
      }
      return '#16a34a';
    };

    return {
      width,
      height,
      nodes: positioned,
      edges: edges
        .map((edge) => ({
          ...edge,
          from: nodeById.get(edge.source),
          to: nodeById.get(edge.target),
          stroke: strokeForInteraction(edge)
        }))
        .filter((edge) => edge.from && edge.to)
    };
  }, [backendPreview, graphSeverityFilter]);

  const mlPredictionLines = useMemo(() => {
    const items = (backendPreview?.interactions || []).filter((item) => item.risk_score != null);
    if (!items.length) {
      return [];
    }

    return items.map((item) => {
      const scoreText = item.risk_score.toFixed(3);
      const levelText = item.interaction_level || item.severity || 'None';
      const levelSource = 'ML primary';
      return `- ${item.drug_a} + ${item.drug_b} | ML Score: ${scoreText} | Final Level: ${levelText} (${levelSource})`;
    });
  }, [backendPreview]);

  useEffect(() => {
    const cleaned = prescriptionItems
      .map((item) => {
        const resolvedDrug = coerceToKnownMedicine(item.drug);
        return { ...item, drug: String(resolvedDrug || item.drug || '').trim() };
      })
      .filter((item) => item.drug);

    if (!cleaned.length) {
      setBackendPreview(null);
      setBackendPreviewError('');
      setIsBackendPreviewLoading(false);
      return;
    }

    const unknownDrugs = Array.from(new Set(cleaned
      .map((item) => item.drug)
      .filter((name) => !isKnownMedicine(name))));
    const usingLocalCatalogFallback = Boolean(medicineCatalogError);

    if (unknownDrugs.length && !usingLocalCatalogFallback) {
      setBackendPreview(null);
      setBackendPreviewError(`Unknown medicine name(s): ${unknownDrugs.join(', ')}. Select medicines from dropdown list.`);
      setIsBackendPreviewLoading(false);
      return;
    }

    if (usingLocalCatalogFallback) {
      setBackendPreview(null);
      if (unknownDrugs.length) {
        setBackendPreviewError(
          `Backend ML preview unavailable in local fallback mode. Unknown medicine name(s): ${unknownDrugs.join(', ')}.`
        );
      } else {
        setBackendPreviewError('Backend ML preview unavailable. Using local safety model from bundled data.');
      }
      setIsBackendPreviewLoading(false);
      return;
    }

    const payload = cleaned.map((item) => formatDrugForAnalysis(item));
    let cancelled = false;

    setIsBackendPreviewLoading(true);
    setBackendPreviewError('');

    scanDrugInteractions(payload)
      .then((response) => {
        if (cancelled) {
          return;
        }
        setBackendPreview(normalizeBackendScan(response));
      })
      .catch((error) => {
        if (cancelled) {
          return;
        }
        setBackendPreview(null);
        setBackendPreviewError(error.message || 'Backend model preview unavailable');
      })
      .finally(() => {
        if (!cancelled) {
          setIsBackendPreviewLoading(false);
        }
      });

    return () => {
      cancelled = true;
    };
  }, [prescriptionItems, coerceToKnownMedicine, formatDrugForAnalysis, isKnownMedicine, medicineCatalogError]);

  const savePrescriptionDraft = async () => {
    setFlowError('');
    const hasTranscriptContext = Boolean((effectiveTranscript || '').trim() || (llmSummary || '').trim());
    if (!hasConsultation && !hasTranscriptContext) {
      setFlowError('Save consultation or add transcript/LLM details before creating prescription.');
      return;
    }

    const cleaned = prescriptionItems
      .map((item) => {
        const resolvedDrug = coerceToKnownMedicine(item.drug);
        return { ...item, drug: String(resolvedDrug || item.drug || '').trim() };
      })
      .filter((item) => item.drug);

    if (!cleaned.length) {
      setFlowError('Add at least one medicine in prescription list.');
      return;
    }

    const usingLocalCatalogFallback = Boolean(medicineCatalogError);

    if (unknownPrescriptionDrugs.length && !usingLocalCatalogFallback) {
      setFlowError(`Unknown medicine name(s): ${unknownPrescriptionDrugs.join(', ')}. Choose only from dropdown medicines.`);
      return;
    }

    if (prescriptionDelivery.mode === 'Room Delivery' && !prescriptionDelivery.roomBed) {
      setFlowError('Select room bed for room delivery.');
      return;
    }

    const formattedDrugs = cleaned.map((item) => formatDrugForAnalysis(item));
    let interactionResult = analyzePrescription(formattedDrugs);

    if (!usingLocalCatalogFallback && !unknownPrescriptionDrugs.length) {
      try {
        const backendScan = await scanDrugInteractions(formattedDrugs);
        interactionResult = normalizeBackendScan(backendScan);
      } catch {
        interactionResult = {
          interactions: interactionResult.interactions,
          overdose_alerts: interactionResult.overdose_alerts,
          model: 'local-ddinter-who'
        };
      }
    } else {
      interactionResult = {
        interactions: interactionResult.interactions,
        overdose_alerts: interactionResult.overdose_alerts,
        model: 'local-ddinter-who'
      };
    }

    const riskAssessment = getRiskAssessment(interactionResult);

    if (interactionResult.interactions.length || interactionResult.overdose_alerts.length) {
      const proceed = window.confirm([
        'Safety warning detected before reporting.',
        `Interactions found: ${interactionResult.interactions.length}`,
        `Dosage alerts: ${interactionResult.overdose_alerts.length}`,
        'Do you want to continue and send to pharmacy?'
      ].join('\n'));

      if (!proceed) {
        return;
      }
    }

    addPrescription({
      id: `RX-${Date.now()}`,
      mrn: selectedMrn,
      drugs: cleaned.map((item) => item.drug),
      schedule: cleaned.map((item) => ({
        drug: item.drug,
        dosageValue: Number(item.dosageValue) || 0,
        dosageUnit: item.dosageUnit || 'mg',
        timingType: item.timingType || 'dayparts',
        timeSlots: item.timeSlots || { morning: true, afternoon: false, evening: false, night: false },
        timesPerDay: getDailyFrequency(item),
        when: getTimingLabel(item),
        food: item.food,
        days: Number(item.days) || 1,
        dailyDoseMg: getDailyDoseMg(item),
        note: (item.notes || '').trim()
      })),
      interactions: interactionResult.interactions,
      overdoseAlerts: interactionResult.overdose_alerts,
      riskLabel: riskAssessment.riskLabel,
      modelRisk: riskAssessment,
      modelVersion: interactionResult.model,
      source: 'VOICE_AUDIO_DETAILS',
      notes: pharmacyNote.trim(),
      deliveryMode: prescriptionDelivery.mode,
      deliveryRoom: prescriptionDelivery.mode === 'Room Delivery' ? prescriptionDelivery.roomBed : '',
      createdAt: new Date().toISOString()
    });
  };

  const exportPdf = () => {
    if (!selectedMrn || !generatedSummary) {
      return;
    }

    const patient = state.patients.find((item) => item.mrn === selectedMrn);
    const profile = state.patientProfiles[selectedMrn] || { allergies: [], medications: [], pastRecords: [] };

    const doc = new jsPDF();
    doc.setFontSize(15);
    doc.text('Consultation Summary Report', 14, 18);
    doc.setFontSize(11);
    doc.text(`Patient: ${patient?.full_name || 'Unknown'}`, 14, 30);
    doc.text(`MRN: ${selectedMrn}`, 14, 37);
    doc.text(`DOB: ${patient?.date_of_birth || '-'}`, 14, 44);
    doc.text(`Phone: ${patient?.phone || '-'}`, 14, 51);
    doc.text(`Allergies: ${profile.allergies.join(', ') || '-'}`, 14, 58);
    doc.text(`Current Medication: ${profile.medications.join(', ') || '-'}`, 14, 65);
    doc.text(`Generated: ${new Date().toLocaleString()}`, 14, 72);
    doc.text('Detailed Clinical Summary:', 14, 82);

    const wrappedSummary = doc.splitTextToSize(generatedSummary, 180);
    doc.text(wrappedSummary, 14, 90);

    doc.addPage();
    doc.text('LL Scan Report (Detailed Bullet Points):', 14, 18);
    const llLines = doc.splitTextToSize(detailedLlReport.map((line) => `• ${line}`).join('\n'), 180);
    doc.text(llLines, 14, 26);

    doc.text('Raw Consultation Transcript:', 14, 130);
    const wrappedTranscript = doc.splitTextToSize(effectiveTranscript || 'No transcript captured.', 180);
    doc.text(wrappedTranscript, 14, 138);

    const latestLabImage = state.labImagingReports.find((item) => item.mrn === selectedMrn && item.imageDataUrl);
    if (latestLabImage?.imageDataUrl) {
      doc.addPage();
      doc.text('Attached Lab Image', 14, 18);
      doc.text(`Report ID: ${latestLabImage.reportId}`, 14, 26);
      doc.addImage(latestLabImage.imageDataUrl, 'JPEG', 14, 34, 180, 120);
    }

    doc.save(`${selectedMrn}-consultation-summary.pdf`);
  };

  const assignToLab = (event) => {
    event.preventDefault();
    if (!assignmentForm.mrn || !assignmentForm.test) {
      return;
    }

    assignPatientToLab({
      mrn: assignmentForm.mrn,
      test: assignmentForm.test,
      priority: assignmentForm.priority,
      notes: assignmentForm.notes,
      requiresAdmission: assignmentForm.requiresAdmission,
      recommendedWard: assignmentForm.recommendedWard,
      doctor: doctorName
    });

    setAssignmentForm((prev) => ({ ...prev, notes: '' }));
  };

  const onAudioUpload = (event) => {
    const file = event.target.files?.[0];
    if (!file) {
      return;
    }

    setAudioFileName(file.name);
    setAudioUrl(URL.createObjectURL(file));
    setUploadedTranscript('');
    setLlmSummary('');
    setLlmError('');
    setIsLlmLoading(true);

    transcribeUploadedAudio(file)
      .then((text) => {
        if (!text) {
          throw new Error('Transcription returned empty text');
        }
        setUploadedTranscript(text);
        return requestLlmAudioSummary(file, text);
      })
      .catch((error) => {
        setLlmError(normalizeNetworkError(error, 'Unable to transcribe uploaded audio.'));
      })
      .finally(() => {
        setIsLlmLoading(false);
      });
  };

  const consultationColumns = [
    { key: 'mrn', title: 'MRN' },
    {
      key: 'patient',
      title: 'Patient',
      render: (row) => state.patients.find((item) => item.mrn === row.mrn)?.full_name || row.mrn
    },
    {
      key: 'createdAt',
      title: 'Captured At',
      render: (row) => new Date(row.createdAt).toLocaleString()
    }
  ];

  const assignmentColumns = [
    { key: 'assignmentId', title: 'Assignment ID' },
    { key: 'patient', title: 'Patient' },
    { key: 'test', title: 'Lab Test' },
    { key: 'priority', title: 'Priority' },
    { key: 'status', title: 'Status' }
  ];

  const rxColumns = [
    { key: 'id', title: 'Rx ID' },
    {
      key: 'patient',
      title: 'Patient',
      render: (row) => state.patients.find((item) => item.mrn === row.mrn)?.full_name || row.mrn
    },
    {
      key: 'riskLabel',
      title: 'Model Risk',
      render: (row) => (row.riskLabel || row.modelRisk?.riskLabel || 'safe').toUpperCase()
    },
    { key: 'status', title: 'Status' },
    {
      key: 'schedule',
      title: 'Schedule',
      render: (row) =>
        (row.schedule || [])
          .map((item) => `${item.drug} ${item.when}/${item.food} (${item.days}d)`)
          .join('; ') || '-'
    },
    {
      key: 'action',
      title: 'Action',
      render: (row) => (
        <button
          type="button"
          className="action-btn"
          disabled={row.status === 'APPROVED'}
          onClick={() => approvePrescription(row.id, doctorName)}
        >
          {row.status === 'APPROVED' ? 'Approved' : 'Approve & Share'}
        </button>
      )
    }
  ];

  const bookingRows = state.doctorAppointmentRequests.map((item) => ({
    ...item,
    flowStatus: state.consultations.some((consultation) => consultation.mrn === item.mrn) ? 'DONE' : item.status
  }));

  return (
    <div className="page-stack">
      <SectionCard
        title="Doctor's Module"
        subtitle="Consultation-first workflow: voice capture, editable prescription, lab assignment, and admission request."
      >
        <div className="kpi-row">
          <div className="kpi-card"><span>Consultations in Progress</span><strong>{summary.consultations_in_progress}</strong></div>
          <div className="kpi-card"><span>Unsigned Notes</span><strong>{summary.unsigned_notes}</strong></div>
          <div className="kpi-card"><span>High Risk Rx Alerts</span><strong>{summary.high_risk_rx_alerts}</strong></div>
          <div className="kpi-card"><span>Lab Assignments</span><strong>{summary.lab_assignments}</strong></div>
          <div className="kpi-card"><span>Rx Pending Approval</span><strong>{summary.pending_prescription_approval}</strong></div>
          <div className="kpi-card"><span>Lab Reports Inbox</span><strong>{summary.lab_reports_inbox}</strong></div>
        </div>
      </SectionCard>

      <SectionCard title="Frontdesk Booking Requests" subtitle="Select a booking request, complete consultation, and track status.">
        <div className="inline-form">
          <button
            type="button"
            className="action-btn"
            onClick={() => consultationRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' })}
          >
            Scroll Down to Consultation
          </button>
        </div>
        <DataTable
          columns={[
            { key: 'requestId', title: 'Request ID' },
            { key: 'patient', title: 'Patient' },
            { key: 'doctorName', title: 'Doctor' },
            { key: 'time', title: 'Time' },
            { key: 'flowStatus', title: 'Status' },
            {
              key: 'select',
              title: 'Select',
              render: (row) => (
                <button
                  type="button"
                  className="action-btn"
                  onClick={() => {
                    setSelectedMrn(row.mrn);
                    consultationRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' });
                  }}
                >
                  Select
                </button>
              )
            }
          ]}
          rows={bookingRows}
        />
      </SectionCard>

      <SectionCard title="Specialty Templates" subtitle="Quick launch forms for common specialties.">
        <div className="pill-list">
          {templates.map((template) => (
            <span key={template.name} className="pill-item">{template.name}</span>
          ))}
        </div>
      </SectionCard>

      <SectionCard
        title="Step 1: Patient Selection & Consultation"
        subtitle="Select patient first, then capture/upload consultation audio to generate report details."
      >
        <div ref={consultationRef} />
        <div className="inline-form">
          <select value={selectedMrn} onChange={(event) => setSelectedMrn(event.target.value)}>
            <option value="">Select patient first</option>
            {state.patients.map((patient) => (
              <option key={patient.mrn} value={patient.mrn}>{patient.full_name} ({patient.mrn})</option>
            ))}
          </select>
          <button type="button" className="action-btn" onClick={toggleVoiceCapture} disabled={!selectedMrn}>
            {isListening ? 'Stop Listening' : 'Start Voice Note'}
          </button>
          <input type="file" accept="audio/*" onChange={onAudioUpload} disabled={!selectedMrn} />
          <button type="button" className="action-btn" onClick={generateLlmFromCurrentTranscript} disabled={!selectedMrn}>
            Generate LLM Details
          </button>
          <button type="button" className="action-btn" onClick={saveConsultation} disabled={!selectedMrn}>Save Consultation</button>
          <button type="button" className="action-btn" onClick={exportPdf} disabled={!selectedMrn}>Export PDF</button>
        </div>
        <textarea
          className="notes-area"
          value={transcript}
          onChange={(event) => setTranscript(event.target.value)}
          placeholder="Type/paste consultation transcript here if audio upload is unavailable"
          disabled={!selectedMrn}
        />
        {audioFileName ? <p className="inline-note">Audio note uploaded: {audioFileName}</p> : null}
        {audioUrl ? <audio controls src={audioUrl} className="audio-player" /> : null}
        {isLlmLoading ? <p className="inline-note">Processing audio with LLM...</p> : null}
        {llmError ? <p className="inline-error">{llmError}</p> : null}
        <div className="kpi-row compact">
          <div className="kpi-card"><span>Symptoms</span><strong>{nlp.symptoms.join(', ') || '-'}</strong></div>
          <div className="kpi-card"><span>Diagnoses</span><strong>{nlp.diagnoses.join(', ') || '-'}</strong></div>
          <div className="kpi-card"><span>Plan</span><strong>{nlp.plans.join(', ') || '-'}</strong></div>
        </div>
        <div className="summary-box">
          <strong>LLM Audio Details</strong>
          <pre>{llmSummary || 'LLM details will appear after audio upload/processing.'}</pre>
        </div>
        <div className="summary-box">
          <strong>Auto Summary</strong>
          <pre>{generatedSummary || 'Summary will appear once voice is captured.'}</pre>
        </div>
        <div className="summary-box">
          <strong>Detailed Bullet Report (LL Scan)</strong>
          <pre>{detailedLlReport.map((line) => `• ${line}`).join('\n')}</pre>
        </div>
        <div className="inline-form">
          <button
            type="button"
            className="action-btn"
            onClick={() => prescriptionRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' })}
            disabled={!selectedMrn}
          >
            Scroll Down to Prescription
          </button>
          {hasConsultation ? <span className="pill-item">Done</span> : null}
        </div>
        {flowError ? <p className="inline-error">{flowError}</p> : null}
      </SectionCard>

      <SectionCard title="Doctor to Lab Assignment" subtitle="Assign patient to lab and notify nurse with complete context.">
        <form className="inline-form" onSubmit={assignToLab}>
          <select
            value={assignmentForm.mrn}
            onChange={(event) => setAssignmentForm((prev) => ({ ...prev, mrn: event.target.value }))}
          >
            {state.patients.map((patient) => (
              <option key={patient.mrn} value={patient.mrn}>{patient.full_name} ({patient.mrn})</option>
            ))}
          </select>
          <input
            value={assignmentForm.test}
            onChange={(event) => setAssignmentForm((prev) => ({ ...prev, test: event.target.value }))}
            placeholder="Lab test / panel"
          />
          <select
            value={assignmentForm.priority}
            onChange={(event) => setAssignmentForm((prev) => ({ ...prev, priority: event.target.value }))}
          >
            <option>High</option>
            <option>Medium</option>
            <option>Routine</option>
          </select>
          <input
            value={assignmentForm.notes}
            onChange={(event) => setAssignmentForm((prev) => ({ ...prev, notes: event.target.value }))}
            placeholder="Handover note for nurse/lab"
          />
          <select
            value={assignmentForm.requiresAdmission ? 'yes' : 'no'}
            onChange={(event) => setAssignmentForm((prev) => ({ ...prev, requiresAdmission: event.target.value === 'yes' }))}
          >
            <option value="no">No Admission Needed</option>
            <option value="yes">Needs Admission</option>
          </select>
          <select
            value={assignmentForm.recommendedWard}
            onChange={(event) => setAssignmentForm((prev) => ({ ...prev, recommendedWard: event.target.value }))}
          >
            <option>Normal Ward</option>
            <option>ICU</option>
          </select>
          <button type="submit" className="action-btn" disabled={!assignmentForm.mrn}>Assign to Lab</button>
        </form>
        <DataTable columns={assignmentColumns} rows={state.careAssignments} />
      </SectionCard>

      {!isSpeechSupported ? <p className="inline-error">Speech recognition is not supported in this browser.</p> : null}
      <SectionCard
        title="Step 2: Prescription Editor & Pharmacy Report"
        subtitle="Create medicines from LLM audio details, edit timing/food/note, add or remove rows, then report to pharmacy."
      >
        <div ref={prescriptionRef} />
        <div className="inline-form">
          <button type="button" className="action-btn" onClick={buildPrescriptionFromAudioDetails} disabled={!selectedMrn}>
            Create from LLM Audio Details
          </button>
          <button type="button" className="action-btn" onClick={addPrescriptionItem} disabled={!selectedMrn}>Add Medicine Row</button>
          <select
            value={prescriptionDelivery.mode}
            onChange={(event) => setPrescriptionDelivery((prev) => ({ ...prev, mode: event.target.value }))}
          >
            <option>Direct</option>
            <option>Room Delivery</option>
          </select>
          {prescriptionDelivery.mode === 'Room Delivery' ? (
            <select
              value={prescriptionDelivery.roomBed}
              onChange={(event) => setPrescriptionDelivery((prev) => ({ ...prev, roomBed: event.target.value }))}
            >
              <option value="">Select room</option>
              {state.beds.filter((item) => item.mrn === selectedMrn).map((bed) => (
                <option key={bed.bed} value={bed.bed}>{bed.bed}</option>
              ))}
            </select>
          ) : null}
          <button type="button" className="action-btn" onClick={savePrescriptionDraft} disabled={!selectedMrn}>Report to Pharmacy</button>
        </div>
        <textarea
          className="notes-area"
          value={pharmacyNote}
          onChange={(event) => setPharmacyNote(event.target.value)}
          placeholder="Doctor note for pharmacy"
          disabled={!selectedMrn}
        />
        {isMedicineCatalogLoading ? <p className="inline-note">Loading model medicine dropdown...</p> : null}
        {medicineCatalogError ? <p className="inline-error">{medicineCatalogError}</p> : null}
        {unknownPrescriptionDrugs.length ? (
          <p className="inline-error">
            {medicineCatalogError
              ? `Unknown medicine name(s): ${unknownPrescriptionDrugs.join(', ')}. Local safety checks will continue, but backend ML preview/reporting may stay unavailable.`
              : `Unknown medicine name(s): ${unknownPrescriptionDrugs.join(', ')}. Please choose from the dropdown.`}
          </p>
        ) : null}

        <div className="summary-box">
          <strong>Prescription Safety Model</strong>
          <pre>
            {safetyPreview
              ? [
                  `Risk: ${safetyPreview.riskLabel.toUpperCase()}`,
                  `Interactions: ${safetyPreview.interactionCount}`,
                  `Dose Alerts: ${safetyPreview.overdoseCount}`,
                  `Backend ML: ${backendPreview ? 'Connected' : backendPreviewError ? 'Unavailable' : 'Checking...'}`,
                  ...prescriptionItems
                    .filter((item) => item.drug?.trim())
                    .map((item) => {
                      const daily = getDailyDoseMg(item);
                      const unitText = item.dosageValue ? `${item.dosageValue}${item.dosageUnit || 'mg'}` : 'no dose';
                      return `- ${item.drug}: ${unitText} × ${getDailyFrequency(item)} = ${daily ? `${daily}mg/day` : 'non-mg/day (WHO check limited)'}`;
                    }),
                  ...(safetyPreview.overdose_alerts || []).map((item) => `- Dose Alert: ${item.drug} (${item.current} > ${item.limit})`),
                  ...(safetyPreview.unknown_drugs || []).map((item) => `- Unknown in model vocab: ${item.input || item.canonical || 'Unnamed drug'}`)
                ].join('\n')
              : 'Add medicines to see model risk check (safe / moderate / risky).'}
          </pre>
          {isBackendPreviewLoading ? <p className="inline-note">Loading backend ML prediction...</p> : null}
          {backendPreviewError ? <p className="inline-error">{backendPreviewError}</p> : null}
        </div>

        <div style={{ display: 'grid', gridTemplateColumns: '1fr', gap: '12px' }}>
          <div className="summary-box" style={{ marginTop: 0 }}>
            <strong>ML Predictions (Pairwise)</strong>
            <pre>{mlPredictionLines.length ? mlPredictionLines.join('\n') : 'No ML scores available for current medicine pairs.'}</pre>
          </div>
        </div>

        <div className="summary-box">
          <strong>Interaction Graph (Doctor Dashboard)</strong>
          <div className="inline-form" style={{ marginTop: '10px' }}>
            <select value={graphSeverityFilter} onChange={(event) => setGraphSeverityFilter(event.target.value)}>
              <option value="All">All Severities</option>
              <option value="Major">Major</option>
              <option value="Moderate">Moderate</option>
              <option value="Minor">Minor</option>
              <option value="None">No Interaction</option>
            </select>
            {interactionGraphView ? <span className="inline-note">Showing {interactionGraphView.edges.length} edge(s)</span> : null}
          </div>
          {interactionGraphView ? (
            <div className="interaction-graph-wrap">
              <svg viewBox={`0 0 ${interactionGraphView.width} ${interactionGraphView.height}`} className="interaction-graph-svg" role="img" aria-label="Drug interaction graph">
                {interactionGraphView.edges.map((edge, idx) => (
                  <g key={`edge-${idx}`}>
                    <line x1={edge.from.x} y1={edge.from.y} x2={edge.to.x} y2={edge.to.y} stroke={edge.stroke} strokeWidth={Math.max(1.5, (Number(edge.risk_score) || 0.2) * 4)} strokeOpacity="0.75" />
                    <title>{`${edge.source} ↔ ${edge.target} | ${edge.interaction_level || edge.severity || 'None'} | score=${edge.risk_score == null ? 'ML only' : Number(edge.risk_score).toFixed(3)} | ${edge.interaction_status || 'No Interaction'}`}</title>
                  </g>
                ))}
                {interactionGraphView.nodes.map((node) => (
                  <g key={node.id}>
                    <circle cx={node.x} cy={node.y} r={node.has_overdose_alert ? 16 : 13} fill={node.has_overdose_alert ? '#fee4e2' : '#dbeafe'} stroke={node.has_overdose_alert ? '#b42318' : '#1d4ed8'} strokeWidth="1.5" />
                    <text x={node.x} y={node.y + 30} textAnchor="middle" fontSize="11" fill="#1f2937">{node.label}</text>
                    <title>{`${node.label}${node.has_overdose_alert ? ' (Dose Alert)' : ''}`}</title>
                  </g>
                ))}
              </svg>
              <p className="inline-note">
                Edge color: green = no interaction, yellow = minor, orange = moderate, red = major. Node ring highlights drugs with WHO DDD overdose alerts.
              </p>
            </div>
          ) : (
            <p className="inline-note">Add medicines to generate and view the interaction graph.</p>
          )}
        </div>

        <div className="prescription-list">
          {prescriptionItems.map((item) => (
            <div key={item.id} className="prescription-row">
              <select
                value={item.drug}
                onChange={(event) => updatePrescriptionItem(item.id, 'drug', event.target.value)}
                disabled={isMedicineCatalogLoading || (!medicineOptions.length && Boolean(medicineCatalogError))}
              >
                <option value="">Select medicine from model</option>
                {item.drug && !isKnownMedicine(item.drug) ? (
                  <option value={item.drug}>{`Unknown: ${item.drug}`}</option>
                ) : null}
                {medicineOptions.map((medicine) => (
                  <option key={medicine} value={medicine}>{medicine}</option>
                ))}
              </select>
              <input type="number" min="0" step="0.1" value={item.dosageValue || ''} onChange={(event) => updatePrescriptionItem(item.id, 'dosageValue', event.target.value)} placeholder="Dosage" />
              <select value={item.dosageUnit || 'mg'} onChange={(event) => updatePrescriptionItem(item.id, 'dosageUnit', event.target.value)}>
                <option value="mg">mg</option>
                <option value="g">g</option>
                <option value="ml">ml</option>
                <option value="l">l</option>
              </select>
              <select value={item.timingType || 'dayparts'} onChange={(event) => updatePrescriptionItem(item.id, 'timingType', event.target.value)}>
                <option value="dayparts">Morning/Afternoon/Evening/Night</option>
                <option value="time-based">Time-based (times/day)</option>
              </select>
              {item.timingType === 'time-based' ? (
                <input
                  type="number"
                  min="1"
                  max="24"
                  value={item.timesPerDay || 1}
                  onChange={(event) => updatePrescriptionItem(item.id, 'timesPerDay', event.target.value)}
                  placeholder="Times/day"
                />
              ) : (
                <div className="inline-form">
                  {['morning', 'afternoon', 'evening', 'night'].map((slot) => (
                    <label key={`${item.id}-${slot}`}>
                      <input
                        type="checkbox"
                        checked={Boolean(item.timeSlots?.[slot])}
                        onChange={(event) =>
                          updatePrescriptionItem(item.id, 'timeSlots', {
                            ...(item.timeSlots || {}),
                            [slot]: event.target.checked
                          })
                        }
                      />
                      {slot.charAt(0).toUpperCase() + slot.slice(1)}
                    </label>
                  ))}
                </div>
              )}
              <select value={item.food} onChange={(event) => updatePrescriptionItem(item.id, 'food', event.target.value)}>
                <option>After Food</option>
                <option>Before Food</option>
              </select>
              <input type="number" min="1" value={item.days} onChange={(event) => updatePrescriptionItem(item.id, 'days', event.target.value)} placeholder="Days" />
              <input value={item.notes || ''} onChange={(event) => updatePrescriptionItem(item.id, 'notes', event.target.value)} placeholder="Medicine note" />
              <button type="button" className="action-btn danger" onClick={() => removePrescriptionItem(item.id)}>Remove</button>
            </div>
          ))}
        </div>
      </SectionCard>

      <SectionCard title="Prescription Approval Queue" subtitle="Only approved prescriptions are visible to Nurse, Patient, and Pharmacy.">
        <DataTable columns={rxColumns} rows={state.prescriptions} />
      </SectionCard>

      <SectionCard title="Saved Consultations" subtitle="Recent doctor notes synced to patient portal timeline.">
        <DataTable columns={consultationColumns} rows={state.consultations} />
      </SectionCard>
    </div>
  );
};

export default DoctorsModulePage;
