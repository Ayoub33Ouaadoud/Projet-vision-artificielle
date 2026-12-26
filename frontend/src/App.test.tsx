import { afterEach, describe, expect, it, vi } from 'vitest';
import { cleanup, render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import App from './App';
import { api } from './services/api';

vi.mock('./services/api', () => ({
  api: {
    base: 'http://127.0.0.1:8000',
    health: vi.fn(),
    dashboard: vi.fn(),
    vehicles: vi.fn(),
    inspections: vi.fn(),
    inspection: vi.fn(),
    me: vi.fn(),
    register: vi.fn(),
    login: vi.fn(),
    logout: vi.fn(),
    logoutAll: vi.fn(),
    changePassword: vi.fn(),
  },
}));

afterEach(() => { cleanup(); window.sessionStorage.clear(); });

const emptyDashboard = {
  vehicles: 0,
  inspections: 0,
  damages: 0,
  damage_categories: {},
  severity_distribution: {},
  estimate_min_total: 0,
  estimate_max_total: 0,
  currency: 'MAD',
  estimates_are_demo_catalog: true,
  recent_inspections: [],
};

function mockInitialApi() {
  window.sessionStorage.setItem('autoinspect.authToken', 'test-session');
  vi.mocked(api.me).mockResolvedValue({ id: 1, email: 'agent@autoinspect.test', full_name: 'Agent Test', role: 'agent' });
  vi.mocked(api.health).mockResolvedValue({ status: 'ok', model_status: 'weights_missing', model_weights: null });
  vi.mocked(api.dashboard).mockResolvedValue(emptyDashboard);
  vi.mocked(api.vehicles).mockResolvedValue([]);
  vi.mocked(api.inspections).mockResolvedValue([]);
}

describe('Application shell and navigation', () => {
  it('renders database-backed empty dashboard and explicit model-unavailable state', async () => {
    mockInitialApi();
    render(<App />);

    expect(await screen.findByRole('heading', { name: /bonjour, équipe inspection/i })).toBeInTheDocument();
    expect(screen.getByText('Analyse IA indisponible')).toBeInTheDocument();
    expect(screen.getByText('Aucune inspection pour le moment')).toBeInTheDocument();
    expect(screen.getByText(/catalogue fictif de démonstration/i)).toBeInTheDocument();
  });

  it('navigates to new inspection and shows required vehicle/media workflow', async () => {
    mockInitialApi();
    const user = userEvent.setup();
    render(<App />);

    const newInspectionButtons = await screen.findAllByRole('button', { name: /nouvelle inspection/i });
    await user.click(newInspectionButtons[0]);
    expect(screen.getByRole('heading', { name: 'Créer une inspection' })).toBeInTheDocument();
    expect(screen.getByText('Identifiant véhicule *')).toBeInTheDocument();
    expect(screen.getByText('Photos ou vidéo')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Lancer l’analyse →' })).toBeDisabled();
  });

  it('navigates to history and reports empty state without seeded data', async () => {
    mockInitialApi();
    const user = userEvent.setup();
    render(<App />);

    await user.click(await screen.findByRole('button', { name: /historique/i }));
    expect(screen.getByRole('heading', { name: 'Historique des inspections' })).toBeInTheDocument();
    expect(screen.getByText('Aucun dossier trouvé')).toBeInTheDocument();
    await waitFor(() => expect(api.inspections).toHaveBeenCalled());
  });

  it('surfaces API errors rather than replacing them with dashboard demo values', async () => {
    window.sessionStorage.setItem('autoinspect.authToken', 'test-session');
    vi.mocked(api.me).mockResolvedValue({ id: 1, email: 'agent@autoinspect.test', full_name: 'Agent Test', role: 'agent' });
    vi.mocked(api.health).mockResolvedValue({ status: 'ok', model_status: 'weights_missing', model_weights: null });
    vi.mocked(api.dashboard).mockRejectedValue(new Error('API inaccessible'));
    vi.mocked(api.vehicles).mockResolvedValue([]);
    vi.mocked(api.inspections).mockResolvedValue([]);
    render(<App />);

    expect(await screen.findByText('API inaccessible')).toBeInTheDocument();
  });

  it('shows login and registration modes when no session exists', async () => {
    const user = userEvent.setup();
    render(<App />);
    expect(await screen.findByRole('heading', { name: 'Accéder à l’espace' })).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Créer un compte' }));
    expect(screen.getByRole('heading', { name: 'Créer votre compte' })).toBeInTheDocument();
    expect(screen.getByText('Nom complet')).toBeInTheDocument();
  });
});
