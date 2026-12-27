import { lazy, Suspense, useEffect, useMemo, useState, type FormEvent } from 'react';
import { api } from './services/api';
import type { AuthResponse, AuthUser, Dashboard, Damage, DamageAnalysis, Estimate, Health, Inspection, InspectionKind, Vehicle } from './types/api';
import './styles.css';

type Page = 'dashboard' | 'new' | 'history' | 'compare' | 'report';
const NAV: Array<{ id: Page; icon: string; label: string }> = [
  { id: 'dashboard', icon: '▦', label: 'Vue d’ensemble' },
  { id: 'new', icon: '＋', label: 'Nouvelle inspection' },
  { id: 'history', icon: '◷', label: 'Historique' },
  { id: 'compare', icon: '⇄', label: 'Comparaison' },
  { id: 'report', icon: '▤', label: 'Rapports' },
];
const CategoryChart = lazy(() => import('./components/DashboardCharts').then(module => ({ default: module.CategoryChart })));
const SeverityChart = lazy(() => import('./components/DashboardCharts').then(module => ({ default: module.SeverityChart })));
const classLabel: Record<string, string> = { scratch: 'Rayure', dent: 'Bosse', crack_glass: 'Fissure vitrage', lamp_broken: 'Feu endommagé' };
const severityLabel: Record<string, string> = { light: 'Léger', moderate: 'Modéré', important: 'Important', critical: 'Critique' };

function formatDate(value?: string) {
  if (!value) return '—';
  return new Intl.DateTimeFormat('fr-FR', { dateStyle: 'medium', timeStyle: 'short' }).format(new Date(value));
}

function App() {
  const [page, setPage] = useState<Page>('dashboard');
  const [dashboard, setDashboard] = useState<Dashboard | null>(null);
  const [health, setHealth] = useState<Health | null>(null);
  const [vehicles, setVehicles] = useState<Vehicle[]>([]);
  const [inspections, setInspections] = useState<Inspection[]>([]);
  const [active, setActive] = useState<Inspection | null>(null);
  const [analysis, setAnalysis] = useState<DamageAnalysis | null>(null);
  const [estimate, setEstimate] = useState<Estimate | null>(null);
  const [comparison, setComparison] = useState<Record<string, unknown> | null>(null);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [loading, setLoading] = useState(false);
  const [authUser, setAuthUser] = useState<AuthUser | null | undefined>(undefined);
  const [authBusy, setAuthBusy] = useState(false);
  const [theme, setTheme] = useState<'light' | 'dark'>(() => {
    try {
      return window.localStorage.getItem('autoinspect.theme') === 'dark' ? 'dark' : 'light';
    } catch {
      return 'light';
    }
  });

  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    try {
      window.localStorage.setItem('autoinspect.theme', theme);
    } catch {
      // Ignore storage errors (private mode / restricted environment).
    }
  }, [theme]);

  const toggleTheme = () => setTheme(current => (current === 'dark' ? 'light' : 'dark'));

  async function refresh() {
    const [healthResult, dashboardResult, vehicleResult, inspectionResult] = await Promise.all([
      api.health(), api.dashboard(), api.vehicles(), api.inspections(),
    ]);
    setHealth(healthResult); setDashboard(dashboardResult); setVehicles(vehicleResult); setInspections(inspectionResult);
  }

  useEffect(() => {
    const token = window.sessionStorage.getItem('autoinspect.authToken');
    if (!token) {
      setAuthUser(null);
      return;
    }
    api.me()
      .then(user => {
        setAuthUser(user);
        refresh().catch((reason: Error) => setError(reason.message));
      })
      .catch(() => {
        window.sessionStorage.removeItem('autoinspect.authToken');
        setAuthUser(null);
      });
  }, []);

  async function openInspection(id: number) {
    setLoading(true); setError('');
    try {
      const result = await api.inspection(id);
      setActive(result); setAnalysis(null); setEstimate(null); setPage('report');
    } catch (reason) { setError((reason as Error).message); }
    finally { setLoading(false); }
  }

  async function completeAuth(response: AuthResponse) {
    window.sessionStorage.setItem('autoinspect.authToken', response.access_token);
    setAuthUser(response.user);
    setError('');
    await refresh().catch((reason: Error) => setError(reason.message));
  }

  async function logout() {
    try {
      await api.logout();
    } catch {
      // La déconnexion locale reste effective si la session serveur a déjà expiré.
    }
    window.sessionStorage.removeItem('autoinspect.authToken');
    setAuthUser(null);
    setDashboard(null);
  }

  async function handleAnalysis(result: DamageAnalysis, inspectionId: number) {
    setAnalysis(result);
    setNotice(result.message);
    const inspection = await api.inspection(inspectionId);
    setActive(inspection);
    if (result.status === 'complete') {
      try { setEstimate(await api.estimate(inspectionId)); } catch (reason) { setError((reason as Error).message); }
    }
    await refresh();
    setPage('report');
  }

  if (authUser === undefined) {
    return <div className="auth-loading">Chargement de la session…</div>;
  }
  if (authUser === null) {
    return <AuthScreen busy={authBusy} setBusy={setAuthBusy} onSuccess={completeAuth} theme={theme} onToggleTheme={toggleTheme} />;
  }

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand"><div className="brand-mark">AI</div><div><b>AutoInspect</b><span>VISION · INSURTECH</span></div></div>
        <div className="workspace-label">ESPACE DE TRAVAIL</div>
        <nav>{NAV.map(item => <button key={item.id} className={`nav-item ${page === item.id ? 'active' : ''}`} onClick={() => { setPage(item.id); setError(''); setNotice(''); }}><span className="nav-icon">{item.icon}</span>{item.label}{item.id === 'new' && <span className="nav-plus">＋</span>}</button>)}</nav>
        <div className="sidebar-bottom"><div className="privacy-icon">◈</div><div><b>Données locales</b><span>Vos médias restent sur cet appareil.</span></div></div>
      </aside>

      <main className="main-area">
        <header className="topbar"><div className="breadcrumbs">Espace inspection <span>/</span> <b>{NAV.find(item => item.id === page)?.label}</b></div><div className="top-actions"><ThemeToggle theme={theme} onToggle={toggleTheme} /><span className="signed-user">{authUser.full_name}</span><button className="logout-button" onClick={() => void logout()}>Déconnexion</button><span className={`model-pill ${health?.model_status === 'ready' ? 'ready' : 'offline'}`}><i />{health?.model_status === 'ready' ? 'Modèle prêt' : 'Modèle indisponible'}</span><div className="avatar">{authUser.full_name.slice(0, 2).toUpperCase()}</div></div></header>
        <div className="content">
          {error && <div className="alert error"><b>Une erreur est survenue</b><span>{error}</span><button onClick={() => setError('')}>×</button></div>}
          {notice && <div className="alert info"><b>Information</b><span>{notice}</span><button onClick={() => setNotice('')}>×</button></div>}
          {health && health.model_status !== 'ready' && <div className="model-banner"><span className="banner-icon">!</span><div><b>Analyse IA indisponible</b><span>Aucun poids entraîné n’est configuré. L’import des médias reste possible, mais aucune prédiction ne sera simulée.</span></div></div>}
          {page === 'dashboard' && <DashboardPage data={dashboard} loading={!dashboard} onNew={() => setPage('new')} onOpen={openInspection} />}
          {page === 'new' && <NewInspectionPage vehicles={vehicles} onDone={handleAnalysis} onError={setError} />}
          {page === 'history' && <HistoryPage inspections={inspections} loading={loading} onSearch={async query => { try { setInspections(await api.inspections(query)); } catch (reason) { setError((reason as Error).message); } }} onOpen={openInspection} />}
          {page === 'compare' && <ComparePage inspections={inspections} onResult={setComparison} onError={setError} result={comparison} />}
          {page === 'report' && <ResultsPage inspection={active} analysis={analysis} estimate={estimate} loading={loading} onError={setError} onEstimate={setEstimate} />}
        </div>
        <footer className="page-footer"><span>AutoInspect AI · Aide à l’expertise, validation humaine requise</span><span>Développement local · API <a href={`${api.base}/docs`} target="_blank" rel="noreferrer">Swagger ↗</a></span></footer>
      </main>
    </div>
  );
}

function ThemeToggle({ theme, onToggle }: { theme: 'light' | 'dark'; onToggle: () => void }) {
  const isDark = theme === 'dark';
  return (
    <button
      type="button"
      className="theme-toggle"
      onClick={onToggle}
      aria-label={isDark ? 'Activer le mode clair' : 'Activer le mode sombre'}
      aria-pressed={isDark}
      title={isDark ? 'Passer en mode clair' : 'Passer en mode sombre'}
    >
      <span className={`theme-option ${!isDark ? 'active' : ''}`} aria-hidden="true">
        <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><circle cx="12" cy="12" r="4" /><path d="M12 2v2M12 20v2M4.93 4.93l1.41 1.41M17.66 17.66l1.41 1.41M2 12h2M20 12h2M6.34 17.66l-1.41 1.41M19.07 4.93l-1.41 1.41" /></svg>
      </span>
      <span className={`theme-option ${isDark ? 'active' : ''}`} aria-hidden="true">
        <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z" /></svg>
      </span>
    </button>
  );
}

function AuthScreen({ busy, setBusy, onSuccess, theme, onToggleTheme }: { busy: boolean; setBusy: (busy: boolean) => void; onSuccess: (response: AuthResponse) => Promise<void>; theme: 'light' | 'dark'; onToggleTheme: () => void }) {
  const [mode, setMode] = useState<'login' | 'register'>('login');
  const [loginEmail, setLoginEmail] = useState('');
  const [loginPassword, setLoginPassword] = useState('');
  const [loginShowPassword, setLoginShowPassword] = useState(false);
  const [registerFullName, setRegisterFullName] = useState('');
  const [registerEmail, setRegisterEmail] = useState('');
  const [registerPassword, setRegisterPassword] = useState('');
  const [registerShowPassword, setRegisterShowPassword] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');

  const isRegister = mode === 'register';
  const showPassword = isRegister ? registerShowPassword : loginShowPassword;
  const setShowPassword = isRegister ? setRegisterShowPassword : setLoginShowPassword;

  function switchMode(nextMode: 'login' | 'register') {
    setMode(nextMode);
    setError('');
    setNotice('');
    setLoginShowPassword(false);
    setRegisterShowPassword(false);
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true); setError(''); setNotice('');
    try {
      if (isRegister) {
        if (registerFullName.trim().length < 2) throw new Error('Votre nom complet est requis.');
        await api.register(registerFullName.trim(), registerEmail.trim(), registerPassword);
        setRegisterFullName('');
        setRegisterEmail('');
        setRegisterPassword('');
        setRegisterShowPassword(false);
        setLoginEmail('');
        setLoginPassword('');
        setLoginShowPassword(false);
        setMode('login');
        setNotice('Compte créé avec succès. Connectez-vous avec votre adresse e-mail et votre mot de passe.');
      } else {
        await onSuccess(await api.login(loginEmail.trim(), loginPassword));
      }
    } catch (reason) {
      setError((reason as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="auth-page">
      <div className="auth-theme-bar"><ThemeToggle theme={theme} onToggle={onToggleTheme} /></div>
      <section className="auth-brand"><div className="brand-mark auth-mark">AI</div><div><h1>AutoInspect</h1><p>Inspection visuelle automobile</p></div></section>
      <section className="auth-card">
        <div className="auth-tabs"><button type="button" className={mode === 'login' ? 'active' : ''} onClick={() => switchMode('login')}>Connexion</button><button type="button" className={mode === 'register' ? 'active' : ''} onClick={() => switchMode('register')}>Créer un compte</button></div>
        <div className="auth-heading"><span>{isRegister ? 'NOUVEL ACCÈS' : 'BIENVENUE'}</span><h2>{isRegister ? 'Créer votre compte' : 'Accéder à l’espace'}</h2><p>{isRegister ? 'Cette inscription ouvre un compte agent local.' : 'Connectez-vous pour gérer les inspections.'}</p></div>
        {error && <div className="alert error"><b>Authentification</b><span>{error}</span></div>}
        {notice && <div className="alert info"><b>Compte créé</b><span>{notice}</span></div>}
        <form key={mode} onSubmit={submit} className="auth-form">
          {isRegister && <label>Nom complet<input name="register-full-name" autoComplete="name" value={registerFullName} onChange={event => setRegisterFullName(event.target.value)} minLength={2} required placeholder="Nom et prénom" /></label>}
          <label>Adresse e-mail<input name={isRegister ? 'register-email' : 'login-email'} type="email" autoComplete="email" value={isRegister ? registerEmail : loginEmail} onChange={event => (isRegister ? setRegisterEmail : setLoginEmail)(event.target.value)} required placeholder="agent@entreprise.ma" /></label>
          <label>Mot de passe<div className="password-field"><input name={isRegister ? 'register-password' : 'login-password'} autoComplete={isRegister ? 'new-password' : 'current-password'} type={showPassword ? 'text' : 'password'} value={isRegister ? registerPassword : loginPassword} onChange={event => (isRegister ? setRegisterPassword : setLoginPassword)(event.target.value)} minLength={isRegister ? 8 : 1} required placeholder="••••••••" /><button type="button" className="password-toggle" onClick={() => setShowPassword(visible => !visible)} aria-label={showPassword ? 'Masquer le mot de passe' : 'Afficher le mot de passe'} aria-pressed={showPassword}>{showPassword ? <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M17.94 17.94A10.94 10.94 0 0 1 12 20C5 20 1 12 1 12a21.77 21.77 0 0 1 5.06-6.94" /><path d="M9.9 4.24A10.94 10.94 0 0 1 12 4c7 0 11 8 11 8a21.8 21.8 0 0 1-2.16 3.19" /><path d="M14.12 14.12a3 3 0 1 1-4.24-4.24" /><line x1="1" y1="1" x2="23" y2="23" /></svg> : <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8S1 12 1 12Z" /><circle cx="12" cy="12" r="3" /></svg>}</button></div></label>
          <button className="button primary auth-submit" disabled={busy}>{busy ? 'Traitement…' : isRegister ? 'Créer le compte →' : 'Se connecter →'}</button>
        </form>
        <small className="auth-note">Les mots de passe sont dérivés avec PBKDF2. La session peut être révoquée au serveur.</small>
      </section>
    </main>
  );
}

function DashboardPage({ data, loading, onNew, onOpen }: { data: Dashboard | null; loading: boolean; onNew: () => void; onOpen: (id: number) => void }) {
  if (loading || !data) return <div className="empty-state">Chargement des données locales…</div>;
  const categoryData = Object.entries(data.damage_categories).map(([key, value]) => ({ name: classLabel[key] || key, count: value }));
  const severityData = Object.entries(data.severity_distribution).map(([key, value]) => ({ name: severityLabel[key] || key, value }));
  return <>
    <div className="page-heading"><div><div className="eyebrow">ESPACE OPÉRATIONNEL</div><h1>Bonjour, équipe inspection <span>✳</span></h1><p>Suivez vos inspections et dossiers véhicule depuis une seule vue.</p></div><button className="button primary" onClick={onNew}>＋ Nouvelle inspection</button></div>
    {data.estimates_are_demo_catalog && <div className="demo-note"><span>ⓘ</span> Les estimations cumulées proviennent d’un catalogue fictif de démonstration, pas de tarifs réels.</div>}
    <section className="stat-grid">
      <StatCard icon="▣" label="Véhicules" value={data.vehicles} foot="Enregistrés localement" color="mint" />
      <StatCard icon="◷" label="Inspections" value={data.inspections} foot="Check-in & check-out" color="blue" />
      <StatCard icon="⌁" label="Dommages signalés" value={data.damages} foot="Prédictions enregistrées" color="orange" />
      <StatCard icon="MAD" label="Fourchette indicative" value={`${data.estimate_min_total.toLocaleString('fr-FR')}–${data.estimate_max_total.toLocaleString('fr-FR')}`} foot="Derniers lots · MAD" color="violet" />
    </section>
    <section className="panel-grid">
      <div className="panel chart-panel"><div className="panel-heading"><div><h2>Dommages par catégorie</h2><p>Comptage issu des analyses enregistrées</p></div><span className="panel-menu">•••</span></div>
        {categoryData.length ? <Suspense fallback={<ChartEmpty label="Chargement du graphique…" />}><CategoryChart data={categoryData} /></Suspense> : <ChartEmpty label="Aucune analyse enregistrée" />}
      </div>
      <div className="panel chart-panel"><div className="panel-heading"><div><h2>Niveaux de gravité</h2><p>Classification indicative, à valider</p></div></div>
        {severityData.length ? <Suspense fallback={<ChartEmpty label="Chargement du graphique…" />}><SeverityChart data={severityData} /></Suspense> : <ChartEmpty label="Aucune gravité mesurée" />}
      </div>
    </section>
    <section className="panel recent-panel"><div className="panel-heading"><div><h2>Activité récente</h2><p>Derniers dossiers créés</p></div><button className="text-button" disabled={!data.recent_inspections.length} onClick={() => { const latest = data.recent_inspections[0]; if (latest) onOpen(latest.id); }}>Voir le dernier dossier ↗</button></div>
      {data.recent_inspections.length ? <div className="table-wrap"><table><thead><tr><th>Référence</th><th>Véhicule</th><th>Type</th><th>Date</th><th>État</th><th /></tr></thead><tbody>{data.recent_inspections.map(row => <tr key={row.id} onClick={() => onOpen(row.id)}><td><b>{row.reference}</b></td><td>{row.vehicle_uid}</td><td><span className={`type-chip ${row.inspection_type === 'check-in' ? 'in' : 'out'}`}>{row.inspection_type}</span></td><td>{formatDate(row.inspected_at)}</td><td><span className="status-dot">●</span> Enregistrée</td><td>↗</td></tr>)}</tbody></table></div> : <ChartEmpty label="Aucune inspection pour le moment" />}
    </section>
  </>;
}

function StatCard({ icon, label, value, foot, color }: { icon: string; label: string; value: string | number; foot: string; color: string }) {
  return <div className="stat-card"><div className={`stat-icon ${color}`}>{icon}</div><span className="stat-label">{label}</span><strong>{value}</strong><small>{foot}</small></div>;
}
function ChartEmpty({ label }: { label: string }) { return <div className="chart-empty"><span>⌁</span><b>{label}</b><small>Les indicateurs se rempliront avec des inspections réelles.</small></div>; }

function NewInspectionPage({ vehicles, onDone, onError }: { vehicles: Vehicle[]; onDone: (result: DamageAnalysis, inspectionId: number) => Promise<void>; onError: (message: string) => void }) {
  const [vehicleId, setVehicleId] = useState('');
  const [newVehicle, setNewVehicle] = useState(vehicles.length === 0);
  const [uid, setUid] = useState(''); const [make, setMake] = useState(''); const [model, setModel] = useState(''); const [registration, setRegistration] = useState('');
  const [kind, setKind] = useState<InspectionKind>('check-in'); const [angle, setAngle] = useState('face_avant'); const [file, setFile] = useState<File | null>(null);
  const [preview, setPreview] = useState(''); const [busy, setBusy] = useState(false);
  useEffect(() => { if (!file) { setPreview(''); return; } const url = URL.createObjectURL(file); setPreview(url); return () => URL.revokeObjectURL(url); }, [file]);

  async function submit(event: FormEvent) {
    event.preventDefault(); if (!file) { onError('Sélectionnez une image ou une vidéo avant de démarrer.'); return; }
    setBusy(true); onError('');
    try {
      let id = Number(vehicleId);
      if (newVehicle || !id) {
        if (!uid.trim()) throw new Error('Renseignez un identifiant véhicule.');
        const vehicle = await api.createVehicle({ vehicle_uid: uid, make: make || null, model: model || null, registration: registration || null }); id = vehicle.id;
      }
      const inspection = await api.createInspection(id, kind);
      if (file.type.startsWith('video/')) {
        const job = await api.analyzeVideo(inspection.id, file, 1);
        if (job.status === 'queued') {
          for (let attempt = 0; attempt < 90; attempt += 1) {
            await new Promise(resolve => window.setTimeout(resolve, 1500));
            const status = await api.analysis(job.job_id);
            if (status.status === 'complete' || status.status === 'failed' || status.status === 'model_unavailable') break;
          }
        }
        const result = await api.analysis(job.job_id);
        await onDone({ status: String(result.status), message: String(result.message || job.message), media_id: null, inspection_id: inspection.id, annotated_url: null, damages: [] }, inspection.id);
      } else {
        await onDone(await api.analyzeImage(inspection.id, file, angle), inspection.id);
      }
    } catch (reason) { onError((reason as Error).message); }
    finally { setBusy(false); }
  }
  return <>
    <div className="page-heading"><div><div className="eyebrow">NOUVEAU DOSSIER</div><h1>Créer une inspection</h1><p>Associez un véhicule, sélectionnez le type d’état des lieux et ajoutez un média.</p></div><span className="step-label">ÉTAPE 01 <i /> MÉDIAS</span></div>
    <form onSubmit={submit} className="inspection-layout">
      <div className="form-column">
        <section className="panel form-panel"><div className="section-title"><span>01</span><div><h2>Véhicule & inspection</h2><p>Les informations d’immatriculation restent facultatives.</p></div></div>
          <div className="field"><label>Véhicule existant</label><select value={newVehicle ? '' : vehicleId} onChange={event => { setVehicleId(event.target.value); setNewVehicle(false); }}><option value="">{vehicles.length ? 'Choisir un véhicule…' : 'Aucun véhicule enregistré'}</option>{vehicles.map(vehicle => <option key={vehicle.id} value={vehicle.id}>{vehicle.vehicle_uid} · {[vehicle.make, vehicle.model].filter(Boolean).join(' ')}</option>)}</select><button type="button" className="text-button" onClick={() => { setNewVehicle(true); setVehicleId(''); }}>＋ Ajouter un véhicule</button></div>
          {newVehicle && <div className="field-grid"><div className="field"><label>Identifiant véhicule *</label><input required value={uid} onChange={event => setUid(event.target.value)} placeholder="Ex. VH-2025-014" /></div><div className="field"><label>Immatriculation (optionnel)</label><input value={registration} onChange={event => setRegistration(event.target.value)} placeholder="AA-123-BB" /></div><div className="field"><label>Marque</label><input value={make} onChange={event => setMake(event.target.value)} placeholder="Marque" /></div><div className="field"><label>Modèle</label><input value={model} onChange={event => setModel(event.target.value)} placeholder="Modèle" /></div></div>}
          <div className="field-grid"><div className="field"><label>Type d’inspection *</label><div className="segmented"><button type="button" className={kind === 'check-in' ? 'selected' : ''} onClick={() => setKind('check-in')}>Check-in</button><button type="button" className={kind === 'check-out' ? 'selected' : ''} onClick={() => setKind('check-out')}>Check-out</button></div></div><div className="field"><label>Angle de prise de vue</label><select value={angle} onChange={event => setAngle(event.target.value)}><option value="face_avant">Avant</option><option value="face_arriere">Arrière</option><option value="cote_gauche">Côté gauche</option><option value="cote_droit">Côté droit</option><option value="detail">Détail</option></select></div></div>
        </section>
        <section className="panel form-panel"><div className="section-title"><span>02</span><div><h2>Photos ou vidéo</h2><p>Formats image JPG/PNG/WEBP ou vidéo MP4 · taille maximale configurée côté serveur.</p></div></div>
          <label className="dropzone"><input type="file" accept="image/jpeg,image/png,image/webp,video/mp4" onChange={event => setFile(event.target.files?.[0] || null)} /><span className="upload-symbol">⇧</span><b>Déposez un fichier ou cliquez pour parcourir</b><small>{file ? file.name : 'JPG, PNG, WEBP ou MP4'}</small></label>
          {preview && <div className="preview-box">{file?.type.startsWith('video/') ? <video controls src={preview} /> : <img src={preview} alt="Aperçu du média sélectionné" />}<button type="button" className="remove-file" onClick={() => setFile(null)}>Retirer</button></div>}
        </section>
      </div>
      <aside className="panel submit-card"><div className="submit-icon">⌁</div><h2>Prêt pour l’analyse</h2><p>Les médias seront stockés localement. Si aucun poids entraîné n’est configuré, le dossier est conservé sans fausses prédictions.</p><ul><li>✓ Vérification du type de fichier</li><li>✓ Angle et type d’inspection enregistrés</li><li>✓ Validation humaine nécessaire</li></ul><button className="button primary full" disabled={busy || !file}>{busy ? <><span className="spinner" /> Analyse en cours…</> : 'Lancer l’analyse →'}</button><small>En continuant, vous confirmez l’autorisation de traiter ce média localement.</small></aside>
    </form>
  </>;
}

function HistoryPage({ inspections, loading, onSearch, onOpen }: { inspections: Inspection[]; loading: boolean; onSearch: (query: string) => void; onOpen: (id: number) => void }) {
  const [query, setQuery] = useState('');
  return <><div className="page-heading"><div><div className="eyebrow">DOSSIERS ENREGISTRÉS</div><h1>Historique des inspections</h1><p>Recherche locale par identifiant véhicule.</p></div></div>
    <section className="panel recent-panel"><div className="toolbar"><div className="search-box"><span>⌕</span><input value={query} onChange={event => setQuery(event.target.value)} onKeyDown={event => { if (event.key === 'Enter') onSearch(query); }} placeholder="Rechercher un véhicule…" /></div><button className="button secondary" onClick={() => onSearch(query)}>Rechercher</button><button className="button ghost" onClick={() => { setQuery(''); onSearch(''); }}>Réinitialiser</button></div>
      {loading ? <ChartEmpty label="Chargement…" /> : inspections.length ? <div className="table-wrap"><table><thead><tr><th>Référence</th><th>Véhicule</th><th>Type</th><th>Date d’inspection</th><th>Statut IA</th><th /></tr></thead><tbody>{inspections.map(item => <tr key={item.id} onClick={() => onOpen(item.id)}><td><b>{item.reference}</b></td><td>{item.vehicle_id}</td><td><span className={`type-chip ${item.inspection_type === 'check-in' ? 'in' : 'out'}`}>{item.inspection_type}</span></td><td>{formatDate(item.inspected_at)}</td><td>{item.status}</td><td>↗</td></tr>)}</tbody></table></div> : <ChartEmpty label="Aucun dossier trouvé" />}
    </section></>;
}

function ResultsPage({ inspection, analysis, estimate, loading, onError, onEstimate }: { inspection: Inspection | null; analysis: DamageAnalysis | null; estimate: Estimate | null; loading: boolean; onError: (message: string) => void; onEstimate: (value: Estimate | null) => void }) {
  const [reportUrl, setReportUrl] = useState('');
  const [busy, setBusy] = useState(false);
  const media = inspection?.media?.find(item => item.media_type === 'image');
  const damages = useMemo(() => inspection?.media.flatMap(item => item.damages) || [], [inspection]);
  if (loading) return <div className="empty-state">Chargement du dossier…</div>;
  if (!inspection) return <><div className="page-heading"><div><div className="eyebrow">DOSSIER</div><h1>Rapports & résultats</h1><p>Sélectionnez un dossier dans l’historique pour consulter ses résultats.</p></div></div><ChartEmpty label="Aucun dossier sélectionné" /></>;
  const inspectionId = inspection.id;

  async function makeEstimate() {
    setBusy(true); onError('');
    try { onEstimate(await api.estimate(inspectionId)); } catch (reason) { onError((reason as Error).message); }
    finally { setBusy(false); }
  }
  async function makeReport() {
    setBusy(true); onError('');
    try { const report = await api.generateReport(inspectionId); setReportUrl(api.reportUrl(report.id)); }
    catch (reason) { onError((reason as Error).message); }
    finally { setBusy(false); }
  }
  return <>
    <div className="page-heading"><div><div className="eyebrow">{inspection.reference} · {inspection.inspection_type.toUpperCase()}</div><h1>Résultats d’inspection</h1><p>Véhicule #{inspection.vehicle_id} · {formatDate(inspection.inspected_at)} · {inspection.human_validation_status}</p></div><div className="heading-actions"><a className="button secondary" href={api.exportUrl(inspection.id, 'json')}>Exporter JSON ↓</a><a className="button secondary" href={api.exportUrl(inspection.id, 'csv')}>CSV ↓</a><button className="button primary" disabled={busy} onClick={makeReport}>Générer PDF</button></div></div>
    {analysis?.status === 'model_unavailable' && <div className="alert warning"><b>Modèle indisponible</b><span>Le média est conservé. Aucun résultat IA n’a été généré.</span></div>}
    <div className="result-grid"><section className="panel media-panel"><div className="panel-heading"><div><h2>Preuve visuelle</h2><p>Comparaison originale / annotation IA</p></div><span className="status-chip">{media?.analysis_status || 'Aucun média'}</span></div>
      {media ? <div className="image-pair"><figure><img src={api.mediaUrl(media.id, 'original')} alt="Photo originale" /><figcaption>Image originale</figcaption></figure><figure>{media.annotated_name ? <img src={api.mediaUrl(media.id, 'annotated')} alt="Image annotée" /> : <div className="image-placeholder">Annotation non disponible</div>}<figcaption>Superposition des instances détectées</figcaption></figure></div> : <ChartEmpty label="Aucun média image dans ce dossier" />}
      <div className="media-disclaimer">Les masques décrivent uniquement les pixels visibles. Pas d’inférence de taille réelle, profondeur ou dommage mécanique.</div>
    </section>
    <section className="panel damages-panel"><div className="panel-heading"><div><h2>Dommages détectés</h2><p>{damages.length} instance(s) · confiance ≠ gravité</p></div><button className="text-button" onClick={makeEstimate}>{busy ? 'Calcul…' : '↻ Estimer'}</button></div>
      {damages.length ? <div className="damage-list">{damages.map(damage => <DamageCard key={damage.id} damage={damage} onError={onError} />)}</div> : <ChartEmpty label="Aucune prédiction enregistrée" />}
    </section></div>
    {estimate && <section className="panel estimate-panel"><div className="panel-heading"><div><h2>Estimation indicative</h2><p>Source : catalogue de démonstration fictif · à confirmer par un expert</p></div><strong className="estimate-total">{estimate.total_min.toLocaleString('fr-FR')} – {estimate.total_max.toLocaleString('fr-FR')} {estimate.currency}</strong></div>{estimate.items.map((item, index) => <div className="estimate-row" key={`${item.operation}-${index}`}><span>{item.operation}<small>{item.part} · dommages #{item.damage_ids.join(', ')}</small></span><b>{item.cost_min.toLocaleString('fr-FR')}–{item.cost_max.toLocaleString('fr-FR')} {estimate.currency}</b></div>)}<p className="muted">{estimate.disclaimer}</p></section>}
    {reportUrl && <div className="alert success"><b>Rapport généré</b><a href={reportUrl} target="_blank" rel="noreferrer">Ouvrir le PDF ↗</a></div>}
  </>;
}

function DamageCard({ damage, onError }: { damage: Damage; onError: (message: string) => void }) {
  const [category, setCategory] = useState(damage.corrected_class || damage.predicted_class);
  const [severity, setSeverity] = useState<Damage['predicted_severity']>(damage.corrected_severity || damage.predicted_severity);
  const [saved, setSaved] = useState(false);
  async function save() {
    try { await api.correctDamage(damage.id, { corrected_class: category, corrected_severity: severity, corrected_by: 'expert' }); setSaved(true); }
    catch (reason) { onError((reason as Error).message); }
  }
  return <div className="damage-item"><div className="damage-top"><span className="damage-symbol">⌁</span><div className="damage-name"><b>{classLabel[category] || category}</b><small>Confiance modèle {Math.round(damage.confidence * 100)}%</small></div><span className={`severity-pill ${severity}`}>{severityLabel[severity] || severity}</span></div><div className="damage-corrections"><label>Catégorie<select value={category} onChange={event => setCategory(event.target.value)}><option value="scratch">Rayure</option><option value="dent">Bosse</option><option value="crack_glass">Fissure vitrage</option><option value="lamp_broken">Feu endommagé</option></select></label><label>Gravité<select value={severity} onChange={event => setSeverity(event.target.value as Damage['predicted_severity'])}><option value="light">Léger</option><option value="moderate">Modéré</option><option value="important">Important</option><option value="critical">Critique</option></select></label><button className="save-correction" onClick={save}>{saved ? '✓ Enregistré' : 'Valider'}</button></div></div>;
}

function ComparePage({ inspections, onResult, onError, result }: { inspections: Inspection[]; onResult: (value: Record<string, unknown>) => void; onError: (message: string) => void; result: Record<string, unknown> | null }) {
  const [before, setBefore] = useState(''); const [after, setAfter] = useState(''); const [busy, setBusy] = useState(false);
  const checkins = inspections.filter(item => item.inspection_type === 'check-in');
  const checkouts = inspections.filter(item => item.inspection_type === 'check-out');
  async function compare() {
    setBusy(true); onError('');
    try { onResult(await api.compare(Number(before), Number(after))); } catch (reason) { onError((reason as Error).message); }
    finally { setBusy(false); }
  }
  const matches = (result?.matches as Array<Record<string, unknown>> | undefined) || [];
  return <><div className="page-heading"><div><div className="eyebrow">SUIVI AVANT / APRÈS</div><h1>Comparer deux inspections</h1><p>La comparaison géométrique reste désactivée sans alignement confirmé par un humain.</p></div></div>
    <section className="panel compare-panel"><div className="compare-select"><label>Inspection check-in<select value={before} onChange={event => setBefore(event.target.value)}><option value="">Sélectionner…</option>{checkins.map(item => <option key={item.id} value={item.id}>{item.reference} · véhicule #{item.vehicle_id}</option>)}</select></label><span className="compare-arrow">⇄</span><label>Inspection check-out<select value={after} onChange={event => setAfter(event.target.value)}><option value="">Sélectionner…</option>{checkouts.map(item => <option key={item.id} value={item.id}>{item.reference} · véhicule #{item.vehicle_id}</option>)}</select></label><button className="button primary" disabled={!before || !after || busy} onClick={compare}>{busy ? 'Comparaison…' : 'Comparer →'}</button></div>
      <div className="compare-warning">⚠ Les nouveaux dommages potentiels ne constituent jamais une preuve de responsabilité. Des angles non comparables imposent une validation humaine.</div>
      {result && <div className="comparison-results"><h2>Résultat conservateur</h2>{matches.length ? matches.map((match, index) => <div className="match-row" key={index}><span className="match-status">{String(match.status)}</span><p>{String(match.explanation)}</p></div>) : <ChartEmpty label="Aucun dommage enregistré pour ces inspections" />}</div>}
    </section></>;
}

export default App;
