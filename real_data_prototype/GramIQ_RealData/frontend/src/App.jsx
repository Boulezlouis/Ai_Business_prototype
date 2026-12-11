import React, { useState, useEffect } from 'react';
import { LineChart, Line, XAxis, YAxis, CartesianGrid, Tooltip, Legend, ResponsiveContainer } from 'recharts';
import AiLab from './AiLab.jsx';
import Beheer from './Beheer.jsx';
import Login from './Login.jsx';
import { schrijf } from './schrijf.js';

// Leeg = hetzelfde adres als het dashboard (de backend serveert het, of de Vite-proxy bij npm run dev).
// Een andere backend kiezen kan met VITE_API_URL, bv. VITE_API_URL=http://192.168.0.10:8000 npm run dev
const API = import.meta.env.VITE_API_URL || '';

const STATUS = {
  ok:      { kleur: '#27ae60', label: 'In orde' },
  laag:    { kleur: '#f39c12', label: 'Binnenkort bijvullen' },
  kritiek: { kleur: '#e74c3c', label: 'Nu bijvullen!' },
  leeg:    { kleur: '#7f1d1d', label: 'LEEG' },
};

function Rij({ label, children }) {
  return (
    <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: '8px' }}>
      <span style={{ color: '#7f8c8d' }}>{label}</span>
      <strong>{children}</strong>
    </div>
  );
}

function BakKaart({ id, info, geselecteerd, onClick }) {
  const s = STATUS[info.status] || STATUS.ok;
  const v = info.voorspelling;
  const pct = Math.min(100, Math.max(0, info.pct_vol));
  return (
    <div onClick={onClick} style={{
      backgroundColor: '#fff', padding: '20px', borderRadius: '10px', cursor: 'pointer',
      boxShadow: geselecteerd ? `0 0 0 3px ${s.kleur}` : '0 4px 6px rgba(0,0,0,0.1)',
      borderTop: `5px solid ${s.kleur}`,
    }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'baseline' }}>
        <h2 style={{ margin: '0 0 4px 0', fontSize: '1.2rem' }}>Bak {id} · {info.product}</h2>
        <span style={{ color: s.kleur, fontWeight: 700, fontSize: '0.85rem' }}>{s.label}</span>
      </div>

      {/* vulniveau */}
      <div style={{ margin: '12px 0 14px', background: '#ecf0f1', borderRadius: '6px', height: '14px', overflow: 'hidden' }}>
        <div style={{ width: `${pct}%`, height: '100%', background: s.kleur, transition: 'width 0.5s' }} />
      </div>

      <Rij label="Gewicht">{(info.gewicht_gram / 1000).toFixed(2)} kg ({info.pct_vol.toFixed(0)}%)</Rij>
      <Rij label="Geschat aantal">{info.stuks} stuks</Rij>
      {v && <Rij label="Verbruik (30 min)">{v.verbruik_g_per_min} g/min</Rij>}

      <div style={{ marginTop: '14px', padding: '12px', background: '#f8f9fa', borderRadius: '8px' }}>
        <div style={{ fontSize: '0.8rem', color: '#7f8c8d', marginBottom: '4px' }}>🤖 AI-voorspelling: leeg om</div>
        {!v ? (
          <div style={{ color: '#95a5a6' }}>Nog te weinig data (min. 10 min)…</div>
        ) : info.status === 'leeg' ? (
          <div style={{ fontSize: '1.4rem', fontWeight: 700, color: s.kleur }}>Nu leeg</div>
        ) : (
          <>
            <div style={{ fontSize: '1.4rem', fontWeight: 700, color: s.kleur }}>
              {v.leeg_om.split(' ')[1]}
              <span style={{ fontSize: '0.9rem', fontWeight: 400, color: '#555' }}> (over {Math.round(v.minuten)} min)</span>
            </div>
            <div style={{ fontSize: '0.8rem', color: '#7f8c8d' }}>
              marge {v.leeg_vroegst} – {v.leeg_laatst}
              {v.leeg_om.split(' ')[0] !== info.timestamp.split(' ')[0] && ' · volgende openingsdag'}
            </div>
          </>
        )}
      </div>

      <div style={{ fontSize: '0.75rem', color: '#bdc3c7', marginTop: '12px', textAlign: 'right' }}>
        ruwe meting {info.gewicht_ruw_gram} g · {info.timestamp}
      </div>
    </div>
  );
}

// Menselijk toezicht: de AI stelt voor, de medewerker bevestigt of past aan (met een reden).
function BevestigCel({ id, b, redenen, onBevestigd }) {
  const [kg, setKg] = useState(String(b.bevestigd?.besteld_kg ?? b.bestel_kg));
  const [reden, setReden] = useState(b.bevestigd?.reden || '');
  const [bewerk, setBewerk] = useState(!b.bevestigd);
  const [bezig, setBezig] = useState(false);
  const [fout, setFout] = useState(null);
  const waarde = parseFloat(kg.replace(',', '.'));
  const afwijking = Number.isFinite(waarde) && Math.abs(waarde - b.bestel_kg) > Math.max(0.5, 0.1 * b.bestel_kg);

  if (b.bevestigd && !bewerk) {
    const r = b.bevestigd.reden;
    return (
      <div style={{ textAlign: 'left' }}>
        <span style={{ color: '#27ae60', fontWeight: 700 }}>✓ {b.bevestigd.besteld_kg} kg</span>
        {r && <span style={{ color: '#7f8c8d', fontSize: '.8rem' }}> · {redenen?.[r] || r}</span>}
        <button className="lab-knop" style={{ marginLeft: '8px', padding: '3px 8px' }} onClick={() => setBewerk(true)}>Wijzig</button>
        <div style={{ color: '#95a5a6', fontSize: '.75rem' }}>bevestigd {b.bevestigd.bevestigd_op.slice(11, 16)}</div>
      </div>
    );
  }

  const bevestig = async (e) => {
    e.preventDefault();
    setBezig(true); setFout(null);
    try {
      await schrijf(API, 'POST', `/api/bestelling/${id}`, { besteld_kg: waarde, reden: afwijking ? reden || null : null });
      setBewerk(false);
      onBevestigd();
    } catch (err) {
      setFout(err.message);
    } finally {
      setBezig(false);
    }
  };

  return (
    <form onSubmit={bevestig} style={{ display: 'flex', flexWrap: 'wrap', gap: '6px', alignItems: 'center', justifyContent: 'flex-end' }}>
      <input type="number" min="0" max="1000" step="0.1" required value={kg} onChange={(e) => setKg(e.target.value)}
        aria-label={`Bestelling bak ${id} in kg`} className="lab-tijd" style={{ width: '80px' }} /> kg
      {afwijking && (
        <select required value={reden} onChange={(e) => setReden(e.target.value)} className="lab-tijd" aria-label={`Reden afwijking bak ${id}`}>
          <option value="">Waarom anders?</option>
          {Object.entries(redenen || {}).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
        </select>
      )}
      <button className="lab-knop accent" type="submit" disabled={bezig || !Number.isFinite(waarde)}>Bevestig</button>
      {fout && <div style={{ flexBasis: '100%', color: '#c0392b', fontSize: '.8rem', textAlign: 'right' }}>{fout}</div>}
    </form>
  );
}

function BestelPaneel({ data, onBevestigd }) {
  if (!data) return null;
  if (!data.beschikbaar) {
    return (
      <div style={{ marginTop: '20px', color: '#7f8c8d', fontSize: '0.85rem' }}>
        ⚠️ Geen bestelmodel geladen. Train het met <code>cd ai &amp;&amp; python bestelmodel.py</code>.
      </div>
    );
  }
  const rijen = Object.entries(data.bakken || {});
  const totaal = rijen.reduce((s, [, b]) => s + (b.kost || 0), 0);
  return (
    <div style={{ marginTop: '30px', backgroundColor: '#fff', padding: '30px', borderRadius: '10px', boxShadow: '0 4px 6px rgba(0,0,0,0.1)' }}>
      <h2 style={{ margin: '0 0 6px 0', color: '#2c3e50' }}>🚚 Bestelvoorstel {data.datum ? `voor ${data.datum}` : ''}</h2>
      <p style={{ margin: '0 0 20px 0', color: '#7f8c8d', fontSize: '0.9rem' }}>
        Berekend om 4u 's ochtends met de verkopen tot en met gisteren. Bestelling = hoeveelheid die op
        {' '}{Math.round((data.kwantiel || 0.8) * 100)}% van de dagen volstaat, plus het normale verlies (bederf).
        {' '}<strong>GramIQ bestelt zelf niets:</strong> jij bevestigt of past aan. Wijk je meer dan 10% af, kies dan waarom
        (zo leert GramIQ bv. welke feestdagen het mist).
      </p>
      {rijen.length === 0 ? (
        <div style={{ color: '#95a5a6' }}>Wachten op metingen…</div>
      ) : (
        <div style={{ overflowX: 'auto' }}>
          <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '0.95rem' }}>
            <thead>
              <tr style={{ textAlign: 'right', color: '#7f8c8d', borderBottom: '2px solid #ecf0f1' }}>
                <th style={{ textAlign: 'left', padding: '8px' }}>Product</th>
                <th style={{ padding: '8px' }}>Verwachte verkoop</th>
                <th style={{ padding: '8px' }}>Verlies</th>
                <th style={{ padding: '8px' }}>Bestellen</th>
                <th style={{ padding: '8px' }}>Inkoopprijs</th>
                <th style={{ padding: '8px' }}>Kost</th>
                <th style={{ padding: '8px', minWidth: '180px' }}>Verkocht tot {data.tijd}</th>
                <th style={{ padding: '8px', minWidth: '230px' }}>Jouw bestelling</th>
              </tr>
            </thead>
            <tbody>
              {rijen.map(([id, b]) => {
                const pct = Math.min(100, (100 * b.verkocht_tot_nu_kg) / Math.max(b.bestel_kg, 0.1));
                return (
                  <tr key={id} style={{ textAlign: 'right', borderBottom: '1px solid #ecf0f1' }}>
                    <td style={{ textAlign: 'left', padding: '8px' }}><strong>Bak {id}</strong> · {b.product}</td>
                    <td style={{ padding: '8px' }}>{b.verwacht_kg} kg</td>
                    <td style={{ padding: '8px' }}>{b.verlies_pct}%</td>
                    <td style={{ padding: '8px', fontWeight: 700, color: '#2980b9' }}>{b.bestel_kg} kg</td>
                    <td style={{ padding: '8px' }}>{b.inkoopprijs_per_kg != null ? `¥${b.inkoopprijs_per_kg}/kg` : '–'}</td>
                    <td style={{ padding: '8px' }}>{b.kost != null ? `¥${b.kost.toFixed(2)}` : '–'}</td>
                    <td style={{ padding: '8px' }}>
                      <div style={{ display: 'flex', alignItems: 'center', gap: '8px', justifyContent: 'flex-end' }}>
                        <div style={{ flex: 1, background: '#ecf0f1', borderRadius: '4px', height: '8px', overflow: 'hidden' }}>
                          <div style={{ width: `${pct}%`, height: '100%', background: pct >= 100 ? '#e74c3c' : '#27ae60' }} />
                        </div>
                        <span>{b.verkocht_tot_nu_kg} kg</span>
                      </div>
                    </td>
                    <td style={{ padding: '8px' }}>
                      <BevestigCel key={`${data.datum}-${id}`} id={id} b={b} redenen={data.redenen} onBevestigd={onBevestigd} />
                    </td>
                  </tr>
                );
              })}
            </tbody>
            <tfoot>
              <tr style={{ textAlign: 'right', color: '#2c3e50' }}>
                <td colSpan={5} style={{ padding: '8px' }}>Totaal inkoop</td>
                <td style={{ padding: '8px', fontWeight: 700 }}>¥{totaal.toFixed(2)}</td>
                <td />
                <td />
              </tr>
            </tfoot>
          </table>
        </div>
      )}
      {data.test && data.test.MAE_model_kg != null && (
        <div style={{ marginTop: '14px', color: '#7f8c8d', fontSize: '0.85rem' }}>
          Getest op jan–jun 2023 (57 producten): gemiddelde fout <strong>{data.test.MAE_model_kg.toFixed(1)} kg</strong> per product per dag
          {' '}(‘zelfde dag vorige week’: {data.test.MAE_vorige_week_kg.toFixed(1)} kg) · bestelling volstaat op
          {' '}{Math.round(100 * data.test.genoeg_met_bestelling)}% van de dagen.
        </div>
      )}
    </div>
  );
}

const WEEKDAG_KORT = ['zo', 'ma', 'di', 'wo', 'do', 'vr', 'za'];

const AIOPS_STATUS = {
  ok:               { kleur: '#27ae60', label: 'In orde' },
  onvoldoende_data: { kleur: '#95a5a6', label: 'Nog te weinig gegevens' },
  waarschuwing:     { kleur: '#f39c12', label: 'Opvolgen' },
  alarm:            { kleur: '#e74c3c', label: 'Alarm' },
};

// AI-Ops: hoe goed waren de voorspellingen ECHT, de laatste 7 dagen (backend/aiops.py)
function AiKwaliteit({ data }) {
  if (!data) return null;
  const s = AIOPS_STATUS[data.status] || AIOPS_STATUS.onvoldoende_data;
  const l = data.leeg_model || {};
  const b = data.bestelmodel || {};
  const dq = data.datakwaliteit || {};
  const mt = data.menselijk_toezicht || {};
  const pct = (x) => (x == null ? '–' : `${Math.round(100 * x)}%`);
  const blok = (titel, st, regels) => {
    const k = AIOPS_STATUS[st] || AIOPS_STATUS.onvoldoende_data;
    return (
      <div style={{ background: '#f8f9fa', borderRadius: '8px', padding: '14px' }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: '8px' }}>
          <strong>{titel}</strong><span style={{ color: k.kleur, fontWeight: 700, fontSize: '0.85rem' }}>{k.label}</span>
        </div>
        {regels.map(([label, waarde]) => <Rij key={label} label={label}>{waarde}</Rij>)}
      </div>
    );
  };
  return (
    <div style={{ marginTop: '30px', backgroundColor: '#fff', padding: '30px', borderRadius: '10px', boxShadow: '0 4px 6px rgba(0,0,0,0.1)' }}>
      <h2 style={{ margin: '0 0 6px 0', color: '#2c3e50' }}>
        🩺 Kwaliteit van de AI <span style={{ color: s.kleur, fontSize: '1rem' }}>· {s.label}</span>
      </h2>
      <p style={{ margin: '0 0 16px 0', color: '#7f8c8d', fontSize: '0.9rem' }}>
        Elke voorspelling wordt achteraf vergeleken met wat er echt gebeurde (laatste {data.venster_dagen} dagen),
        naast de cijfers uit de test (tussen haakjes).
      </p>
      {data.alarmen?.length > 0 && (
        <ul style={{ margin: '0 0 16px 0', padding: '12px 12px 12px 30px', background: '#fdecea', borderRadius: '8px', color: '#922b21' }}>
          {data.alarmen.map((a) => <li key={a}>{a}</li>)}
        </ul>
      )}
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(240px, 1fr))', gap: '16px' }}>
        {blok('⏱️ Wanneer leeg?', l.status, [
          ['Keer echt leeg', l.leeg_momenten ?? 0],
          ['Fout AI', l.mae_model_min != null ? `${l.mae_model_min} min (${Math.round(l.referentie_test?.mae_model_min || 0)})` : '–'],
          ['Fout simpele regel', l.mae_baseline_min != null ? `${l.mae_baseline_min} min` : '–'],
          ['Binnen de marge', `${pct(l.dekking_marge)} (${pct(l.referentie_test?.dekking_marge)})`],
        ])}
        {blok('🚚 Bestelling', b.status, [
          ['Dagen bekeken', b.dagen ?? 0],
          ['Volstond', `${pct(b.volstond)} (${pct(b.referentie_test?.volstond)})`],
          ['Fout per product', b.mae_kg != null ? `${b.mae_kg} kg` : '–'],
        ])}
        {blok('📡 Weegschalen', dq.status, [
          ['Metingen aanvaard', new Intl.NumberFormat('nl-BE').format(dq.ontvangen || 0)],
          ['Geweigerd (ongeldig)', dq.geweigerd || 0],
          ['Stil gevallen', dq.stille_weegschalen?.length ? dq.stille_weegschalen.join(', ') : 'geen'],
        ])}
        {blok('🧑 Medewerkers beslissen', mt.status, [
          ['Bestellingen bevestigd', mt.bevestigd ?? 0],
          ['Voorstel aangepast', pct(mt.aangepast_pct)],
          ['Meest gegeven reden', Object.keys(mt.redenen || {})[0]?.replaceAll('_', ' ') || '–'],
        ])}
      </div>
    </div>
  );
}

function StatusBalk({ status, onAfmelden }) {
  if (status === undefined) return <div className="statusbalk">Verbinden met de backend …</div>;
  if (!status) return <div className="statusbalk"><span className="stip rood" />Backend niet bereikbaar. Draait start.py nog?</div>;
  const m = status.mqtt || {};
  const t = status.simulatietijd ? new Date(status.simulatietijd.replace(' ', 'T')) : null;
  return (
    <div className="statusbalk">
      <span><span className={`stip ${m.verbonden ? 'groen' : 'rood'}`} />MQTT {m.verbonden ? 'verbonden' : 'niet verbonden'}</span>
      <span>📡 {new Intl.NumberFormat('nl-BE').format(m.berichten || 0)} metingen ontvangen</span>
      <span>🕐 {t ? `winkeltijd ${WEEKDAG_KORT[t.getDay()]} ${t.toLocaleDateString('nl-BE')} ${t.toTimeString().slice(0, 5)}` : 'wachten op de simulator …'}</span>
      <span>🤖 {status.ai_model ? 'AI-model geladen' : 'geen AI-model (baseline)'}</span>
      {onAfmelden && <button className="afmelden" onClick={onAfmelden}>Afmelden</button>}
    </div>
  );
}

function Dashboard({ onAfmelden, onVerlopen }) {
  const [bakken, setBakken] = useState({});
  const [geselecteerd, setGeselecteerd] = useState('01');
  const [history, setHistory] = useState([]);
  const [model, setModel] = useState(null);
  const [bestelling, setBestelling] = useState(null);
  const [status, setStatus] = useState(undefined);
  const [aiops, setAiops] = useState(null);
  const tabUitHash = () => ({ '#lab': 'lab', '#beheer': 'beheer' })[window.location.hash] || 'live';
  const [tab, setTab] = useState(tabUitHash);

  useEffect(() => {
    const kies = () => setTab(tabUitHash());
    window.addEventListener('hashchange', kies);
    return () => window.removeEventListener('hashchange', kies);
  }, []);

  useEffect(() => {
    // 401 = sessie verlopen (na 12 uur of na een herstart van de backend): terug naar de aanmeldpagina
    const haal = () => fetch(`${API}/api/status`)
      .then(r => { if (r.status === 401) { onVerlopen(); return undefined; } return r.json(); })
      .then(d => d !== undefined && setStatus(d)).catch(() => setStatus(null));
    haal();
    const i = setInterval(haal, 2000);
    return () => clearInterval(i);
  }, []);

  const haalBestelling = () => fetch(`${API}/api/bestelling`).then(r => r.json()).then(setBestelling).catch(() => {});
  useEffect(() => {
    const haal = haalBestelling;
    haal();
    const i = setInterval(haal, 5000);
    return () => clearInterval(i);
  }, []);

  useEffect(() => {
    fetch(`${API}/api/model`).then(r => r.json()).then(setModel).catch(() => {});
  }, []);

  useEffect(() => {
    const haal = () => fetch(`${API}/api/aiops`).then(r => r.json()).then(setAiops).catch(() => {});
    haal();
    const i = setInterval(haal, 10000);
    return () => clearInterval(i);
  }, []);

  useEffect(() => {
    const fetchData = async () => {
      try {
        const res = await fetch(`${API}/api/bakken`);
        setBakken(await res.json());
        const h = await fetch(`${API}/api/historiek/${geselecteerd}`);
        if (h.ok) setHistory(await h.json());
      } catch (e) {
        console.error('Kan niet verbinden met de backend', e);
      }
    };
    fetchData();
    const interval = setInterval(fetchData, 1000);
    return () => clearInterval(interval);
  }, [geselecteerd]);

  const sel = bakken[geselecteerd];
  const test = model?.rapport?.['Test (jan-jun 2023)'];

  return (
    <div className="pagina" style={{ maxWidth: '1200px', margin: '0 auto' }}>
      <header style={{ marginBottom: '30px', borderBottom: '2px solid #ddd', paddingBottom: '0' }}>
        <h1 style={{ margin: 0, color: '#2c3e50' }}>⚖️ GramIQ Live Dashboard · echte verkoopdata</h1>
        <p style={{ margin: '5px 0 0 0', color: '#7f8c8d' }}>
          Weegschalen onder 4 groentebakken, gevoed met echte verkopen van een supermarkt (2020–2023) ·
          AI-voorspelling wanneer elke bak leeg is · bestelvoorstel per dag
        </p>
        <StatusBalk status={status} onAfmelden={onAfmelden} />
        <nav className="tabs" aria-label="Onderdelen">
          <a href="#live" aria-current={tab === 'live' ? 'page' : undefined}>📡 Live winkel</a>
          <a href="#lab" aria-current={tab === 'lab' ? 'page' : undefined}>🧪 AI-lab: probeer zelf</a>
          <a href="#beheer" aria-current={tab === 'beheer' ? 'page' : undefined}>⚙️ Beheer</a>
        </nav>
      </header>

      {tab === 'lab' ? <AiLab api={API} /> : tab === 'beheer' ? <Beheer api={API} /> : <>

      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(300px, 1fr))', gap: '20px', marginBottom: '40px' }}>
        {Object.keys(bakken).length === 0 ? (
          <div style={{ padding: '20px', backgroundColor: '#fff', borderRadius: '8px', borderLeft: '5px solid #f39c12' }}>
            Wachten op metingen van de simulator… Die start een paar seconden na de backend. Probeer intussen het 🧪 AI-lab.
          </div>
        ) : (
          Object.entries(bakken).map(([id, info]) => (
            <BakKaart key={id} id={id} info={info} geselecteerd={id === geselecteerd} onClick={() => setGeselecteerd(id)} />
          ))
        )}
      </div>

      <div style={{ backgroundColor: '#fff', padding: '30px', borderRadius: '10px', boxShadow: '0 4px 6px rgba(0,0,0,0.1)' }}>
        <h2 style={{ margin: '0 0 6px 0', color: '#2c3e50' }}>
          📈 Gewicht en voorspelling – Bak {geselecteerd}{sel ? ` (${sel.product})` : ''}
        </h2>
        <p style={{ margin: '0 0 20px 0', color: '#7f8c8d', fontSize: '0.9rem' }}>
          Gefilterd gewicht per minuut (laatste 4 uur simulatietijd). Klik op een bak om te wisselen.
        </p>
        <div style={{ width: '100%', height: 400 }}>
          <ResponsiveContainer>
            <LineChart data={history}>
              <CartesianGrid strokeDasharray="3 3" vertical={false} />
              <XAxis dataKey="tijd" minTickGap={30} />
              <YAxis yAxisId="g" tickFormatter={v => `${(v / 1000).toFixed(0)} kg`} />
              <YAxis yAxisId="m" orientation="right" tickFormatter={v => `${v} min`} />
              <Tooltip />
              <Legend />
              <Line yAxisId="g" type="stepAfter" dataKey="gewicht" stroke="#2980b9" name="Gewicht (gram)" strokeWidth={2} dot={false} isAnimationActive={false} />
              <Line yAxisId="m" type="monotone" dataKey="voorspelling_min" stroke="#e67e22" name="Voorspeld: leeg over (min)" strokeWidth={2} dot={false} strokeDasharray="5 3" isAnimationActive={false} connectNulls />
            </LineChart>
          </ResponsiveContainer>
        </div>
      </div>

      <BestelPaneel data={bestelling} onBevestigd={haalBestelling} />

      <AiKwaliteit data={aiops} />

      {model && (
        <div style={{ marginTop: '20px', color: '#7f8c8d', fontSize: '0.85rem' }}>
          {model.geladen && test ? (
            <>🤖 AI-model geladen · gemiddelde fout op jan–jun 2023 (nooit gezien tijdens training): <strong>{test.MAE_model_min.toFixed(1)} min</strong>
              {' '}(simpele berekening gewicht ÷ verbruik: {test.MAE_baseline_min.toFixed(1)} min)</>
          ) : (
            <>⚠️ Geen AI-model geladen – backend gebruikt de simpele berekening. Train het model in de map <code>ai/</code>.</>
          )}
        </div>
      )}
      </>}
    </div>
  );
}

// Aanmelden vóór het dashboard (enkel als de backend een login vraagt, zoals in productie).
function App() {
  const [sessie, setSessie] = useState(undefined);
  const controleer = () => fetch(`${API}/api/sessie`).then(r => r.json()).then(setSessie)
    .catch(() => setSessie({ login_vereist: false, aangemeld: true, offline: true }));
  useEffect(() => { controleer(); }, []);

  if (sessie === undefined) return null;
  if (sessie.login_vereist && !sessie.aangemeld) {
    return <Login api={API} onAangemeld={() => setSessie({ ...sessie, aangemeld: true })} />;
  }
  const afmelden = sessie.login_vereist ? async () => {
    await schrijf(API, 'POST', '/api/logout', {}).catch(() => {});
    setSessie({ ...sessie, aangemeld: false });
  } : null;
  return <Dashboard onAfmelden={afmelden} onVerlopen={() => setSessie({ ...sessie, aangemeld: false })} />;
}

export default App;
