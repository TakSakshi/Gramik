import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { vi, describe, it, expect, beforeEach } from 'vitest';
import api from '../api/client';
import { AuthProvider } from '../context/AuthContext';
import BuyerOrderPage from '../pages/BuyerOrderPage';
import LoginPage from '../pages/LoginPage';
import PricesPage from '../pages/PricesPage';
import SimulatorPage from '../pages/SimulatorPage';

vi.mock('../api/client', () => ({
  default: {
    get: vi.fn(),
    post: vi.fn(),
    put: vi.fn(),
    patch: vi.fn(),
    interceptors: { request: { use: vi.fn() }, response: { use: vi.fn() } },
  },
}));

vi.mock('../context/WebSocketContext', () => ({
  useWebSocket: () => ({ connected: true, subscribe: () => () => {} }),
  WebSocketProvider: ({ children }) => children,
}));

describe('Gramik Frontend Core Interactions', () => {
  beforeEach(() => {
    vi.resetAllMocks();
    localStorage.clear();
    api.get.mockResolvedValue({
      data: { id: 1, name: 'Admin Coordinator', email: 'admin@gramik.in', role: 'admin', active: true },
    });
  });

  it('renders login form and allows quick demo sign-in', async () => {
    api.post.mockResolvedValueOnce({
      data: {
        access_token: 'jwt-token-123',
        agent: { id: 1, name: 'Admin Coordinator', email: 'admin@gramik.in', role: 'admin', active: true },
      },
    });

    render(
      <AuthProvider>
        <MemoryRouter>
          <LoginPage />
        </MemoryRouter>
      </AuthProvider>
    );

    expect(screen.getByText('Gramik Price Intelligence')).toBeInTheDocument();
    const user = userEvent.setup();
    await user.click(screen.getByRole('button', { name: /Sign in to Dashboard/i }));

    await waitFor(() => {
      expect(api.post).toHaveBeenCalledWith('/api/auth/login', {
        email: 'admin@gramik.in',
        password: 'admin123',
      });
    });
    expect(localStorage.getItem('gramik_token')).toBe('jwt-token-123');
    const saved = JSON.parse(localStorage.getItem('gramik_saved_credentials') || '[]');
    expect(saved.length).toBeGreaterThanOrEqual(3);
  });

  it('signs in with locally saved credential and stores new logins locally', async () => {
    api.post.mockResolvedValue({
      data: {
        access_token: 'jwt-agent-456',
        agent: { id: 2, name: 'Rajesh Sharma', email: 'rajesh@gramik.in', role: 'agent', active: true },
      },
    });

    render(
      <AuthProvider>
        <MemoryRouter>
          <LoginPage />
        </MemoryRouter>
      </AuthProvider>
    );

    const user = userEvent.setup();
    await user.click(screen.getByText('rajesh@gramik.in'));
    await waitFor(() => {
      expect(api.post).toHaveBeenCalledWith('/api/auth/login', {
        email: 'rajesh@gramik.in',
        password: 'gramik123',
      });
    });
  });

  it('loads retailer chat in WhatsApp Simulator and sends a rate query', async () => {
    api.get.mockImplementation((url) => {
      if (url === '/api/chat/retailers') {
        return Promise.resolve({
          data: [
            {
              retailer_id: 1,
              phone: '+919810000000',
              shop_name: 'Kisan Agro Kendra',
              owner_name: 'Ramesh',
              district: 'Lucknow',
              language: 'hi',
              conversation_id: 10,
              status: 'OPEN',
              state: 'IDLE',
            },
          ],
        });
      }
      if (url === '/api/chat/retailer/1/conversation') {
        return Promise.resolve({
          data: {
            conversation_id: 10,
            state: 'IDLE',
            status: 'OPEN',
            agent: null,
            retailer: {
              id: 1,
              phone: '+919810000000',
              shop_name: 'Kisan Agro Kendra',
              owner_name: 'Ramesh',
              district: 'Lucknow',
              pin_code: '226001',
              language: 'hi',
            },
            clusters: [{ id: 1, label: 'DAP 50kg | Lucknow | Rs. 1340-1360' }],
            district_prices: [{ sku_id: 1, product_name: 'DAP 50kg', price: 1350, dark_store: 'Lucknow Hub' }],
            messages: [],
          },
        });
      }
      return Promise.resolve({ data: [] });
    });

    api.post.mockResolvedValueOnce({
      data: {
        conversation_id: 10,
        state: 'SKU_MENU',
        status: 'OPEN',
        retailer: {
          id: 1,
          phone: '+919810000000',
          shop_name: 'Kisan Agro Kendra',
          owner_name: 'Ramesh',
          district: 'Lucknow',
          pin_code: '226001',
          language: 'hi',
        },
        clusters: [],
        district_prices: [],
        messages: [
          { id: 1, direction: 'INBOUND', body: 'DAP ka rate', timestamp: new Date().toISOString() },
          { id: 2, direction: 'OUTBOUND', body: 'DAP 50kg - Rs. 1350/bag', timestamp: new Date().toISOString() },
        ],
      },
    });

    render(<SimulatorPage />);

    await waitFor(() => {
      expect(screen.getByText(/State: IDLE/)).toBeInTheDocument();
    });

    const user = userEvent.setup();
    const input = screen.getByLabelText('Send message as retailer');
    await user.type(input, 'DAP ka rate');
    await user.click(screen.getByRole('button', { name: 'Send message' }));

    await waitFor(() => {
      expect(api.post).toHaveBeenCalledWith('/api/chat/simulator/webhook', {
        phone: '+919810000000',
        message: 'DAP ka rate',
      });
      expect(screen.getByText(/DAP 50kg - Rs. 1350\/bag/)).toBeInTheDocument();
    });
  });

  it('renders live prices and triggers a price simulator run', async () => {
    api.get.mockImplementation((url) => {
      if (url === '/api/prices') {
        return Promise.resolve({
          data: {
            total: 1,
            page: 1,
            page_size: 20,
            items: [
              {
                id: 1,
                sku_id: 1,
                sku_code: 'GRM-FERT-001',
                product_name: 'DAP 50kg',
                brand: 'IFFCO',
                pack_size: '50kg',
                unit: 'bag',
                category: 'Fertilisers',
                location_id: 1,
                district: 'Lucknow',
                dark_store: 'Lucknow Central Hub',
                current_price: 1350,
                previous_price: 1340,
                pct_change: 0.75,
                updated_at: new Date().toISOString(),
                cluster_id: 1,
              },
            ],
          },
        });
      }
      if (url === '/api/prices/simulator/status') {
        return Promise.resolve({ data: { running: false, next_run_at: null } });
      }
      return Promise.resolve({ data: [] });
    });

    api.post.mockResolvedValueOnce({
      data: { run_id: 25, rows_changed: 8, changes_logged: 4, alerts: { sent: 3 } },
    });

    render(<PricesPage />);

    await waitFor(() => {
      expect(screen.getByText('DAP 50kg')).toBeInTheDocument();
    });

    const user = userEvent.setup();
    await user.click(screen.getByRole('button', { name: /Run Price Simulator/i }));

    await waitFor(() => {
      expect(api.post).toHaveBeenCalledWith('/api/prices/run', {
        variation_percent: 4.5,
        trigger_alerts: true,
      });
      expect(screen.getByText(/Price run #25 finished/i)).toBeInTheDocument();
    });
  });

  it('allows buyer to select product + qty, computes final bill at current price, and locks deal', async () => {
    api.get.mockImplementation((url) => {
      if (url === '/api/retailers') {
        return Promise.resolve({
          data: {
            items: [{ id: 1, shop_name: 'Kisan Agro Kendra', owner_name: 'Ramesh', district: 'Lucknow' }],
          },
        });
      }
      if (url === '/api/prices') {
        return Promise.resolve({
          data: {
            items: [
              {
                sku_id: 1,
                sku_code: 'GRM-FERT-001',
                product_name: 'DAP 50kg',
                brand: 'IFFCO',
                pack_size: '50kg',
                unit: 'bag',
                category: 'Fertilisers',
                location_id: 1,
                district: 'Lucknow',
                dark_store: 'Lucknow Central Hub',
                current_price: 1350,
                pct_change: 0,
              },
            ],
          },
        });
      }
      return Promise.resolve({ data: [] });
    });

    api.post.mockResolvedValueOnce({
      data: {
        id: 99,
        order_number: 'GRM-1099',
        shop_name: 'Kisan Agro Kendra',
        district: 'Lucknow',
        total: 13500,
        price_locked: true,
        locked_at: new Date().toISOString(),
        items: [{ id: 1, product_name: 'DAP 50kg', quantity: 10, unit_price: 1350, subtotal: 13500 }],
      },
    });

    render(
      <MemoryRouter>
        <BuyerOrderPage />
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByText('DAP 50kg')).toBeInTheDocument();
    });

    const user = userEvent.setup();
    const qtyInput = screen.getByLabelText('Quantity for DAP 50kg');
    await user.clear(qtyInput);
    await user.type(qtyInput, '10');

    expect(screen.getByText(/13,500\.00/)).toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: /Lock Deal & Place Order/i }));

    await waitFor(() => {
      expect(api.post).toHaveBeenCalledWith('/api/orders', {
        retailer_id: 1,
        district: 'Lucknow',
        items: [{ sku_id: 1, quantity: 10, location_id: 1 }],
      });
      expect(screen.getByText(/Deal Locked & Order Placed: #GRM-1099/i)).toBeInTheDocument();
    });
  });
});
