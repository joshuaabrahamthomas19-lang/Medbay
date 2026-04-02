import React, { useMemo, useState } from 'react';
import './DrugSafeDashboard.css';
import { useEhr } from '../context/EhrContext';

const DrugSafeDashboard = ({ embedded = false, defaultMrn = '', voiceTranscript = '' }) => {
    const { analyzePrescriptionFromVoice, addPrescription, state } = useEhr();
    const [results, setResults] = useState(null);
    const [selectedMrn, setSelectedMrn] = useState(defaultMrn || state.patients[0]?.mrn || '');
    const [days, setDays] = useState(5);
    const [timeOfDay, setTimeOfDay] = useState('Morning');
    const [foodTiming, setFoodTiming] = useState('After Food');
    const [error, setError] = useState('');

    const parsedResults = useMemo(() => {
        if (!results) {
            return { overdose_alerts: [], interactions: [], drug_profiles: [] };
        }

        return {
            overdose_alerts: Array.isArray(results.overdose_alerts) ? results.overdose_alerts : [],
            interactions: Array.isArray(results.interactions) ? results.interactions : [],
            drug_profiles: Array.isArray(results.drug_profiles) ? results.drug_profiles : []
        };
    }, [results]);

    const handleScan = () => {
        setError('');
        if (!voiceTranscript.trim()) {
            setError('Capture consultation voice note transcript first. Manual drug entry is disabled.');
            return;
        }

        const data = analyzePrescriptionFromVoice(voiceTranscript);
        if (!data.parsed_drugs.length) {
            setError('No recognizable medicine names found in voice transcript against local DrugBank subset.');
            setResults(null);
            return;
        }
        setResults(data);
    };

    const savePrescription = () => {
        if (!results || !selectedMrn) {
            return;
        }

        addPrescription({
            id: `RX-${Date.now()}`,
            mrn: selectedMrn,
            drugs: results.parsed_drugs || [],
            schedule: (results.parsed_drugs || []).map((drug) => ({
                drug,
                when: timeOfDay,
                food: foodTiming,
                days: Number(days) || 1
            })),
            interactions: parsedResults.interactions,
            overdoseAlerts: parsedResults.overdose_alerts,
            createdAt: new Date().toISOString()
        });
    };

    return (
        <div className={`dashboard-container${embedded ? ' embedded' : ''}`}>
            {!embedded && <h1>🚀 DrugSafe Pro</h1>}
            <div className="dashboard-controls">
                <select value={selectedMrn} onChange={(e) => setSelectedMrn(e.target.value)}>
                    {state.patients.map((patient) => (
                        <option key={patient.mrn} value={patient.mrn}>{patient.full_name} ({patient.mrn})</option>
                    ))}
                </select>
                <select value={timeOfDay} onChange={(e) => setTimeOfDay(e.target.value)}>
                    <option>Morning</option>
                    <option>Afternoon</option>
                    <option>Evening</option>
                    <option>Night</option>
                </select>
                <select value={foodTiming} onChange={(e) => setFoodTiming(e.target.value)}>
                    <option>After Food</option>
                    <option>Before Food</option>
                </select>
                <input
                    type="number"
                    min="1"
                    value={days}
                    onChange={(e) => setDays(e.target.value)}
                    placeholder="Days"
                />
            </div>
            <div className="summary-box">
                <strong>Voice Transcript Source</strong>
                <pre>{voiceTranscript || 'No voice transcript available yet.'}</pre>
            </div>
            <button className="scan-button" onClick={handleScan}>Analyze Prescription</button>
            {results ? <button className="scan-button secondary" onClick={savePrescription}>Save to Patient EHR</button> : null}

            {error && <div className="error-text">{error}</div>}

            {results && (
                <div className="results-area">
                    {!parsedResults.interactions.length && !parsedResults.overdose_alerts.length ? (
                        <div className="alert-box ok">✅ No high-risk interactions detected in the local DDInter subset for this combination.</div>
                    ) : null}

                    {/* Display Overdose Alerts */}
                    {parsedResults.overdose_alerts.map((alert, i) => (
                        <div key={i} className="alert-box critical">
                            ⚠️ <strong>Overdose Warning:</strong> {alert.drug} 
                            <p>WHO Limit: {alert.limit} | Prescribed: {alert.current}</p>
                        </div>
                    ))}

                    {/* Display Interactions */}
                    {parsedResults.interactions.map((inter, i) => (
                        <div key={i} className="alert-box warning">
                            🛑 <strong>Interaction ({inter.level}):</strong> {inter.drug_a} + {inter.drug_b}
                            <p>{inter.description}</p>
                        </div>
                    ))}

                    {parsedResults.drug_profiles.slice(0, 4).map((profile, i) => (
                        <div key={i} className="alert-box profile">
                            <strong>{profile.name}</strong>
                            <p>{profile.description}</p>
                        </div>
                    ))}
                </div>
            )}
        </div>
    );
};

export default DrugSafeDashboard;