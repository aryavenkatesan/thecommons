import { cleanup, fireEvent, screen, waitFor, within } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { renderWithClient } from '../../../../vitest.setup';
import { useAuth } from '../../../hooks/useAuth';
import type { BusinessProfile } from '../../../models/businessModels';
import { getBusinesses } from '../../../services/businessService';
import PartnersPage from '../page';

vi.mock('../../../hooks/useAuth', () => ({ useAuth: vi.fn() }));
vi.mock('../../../services/businessService', () => ({ getBusinesses: vi.fn() }));
vi.mock('../../../services/eventService', () => ({
    getTowns: async () => [{ slug: 'carrboro', name: 'Carrboro' }],
}));

const listBusinesses = vi.mocked(getBusinesses);
const refreshSession = vi.fn();

const bakery: BusinessProfile = {
    uuid: 'b1',
    business_name: 'Salt & Rye',
    description: 'Bread for events.',
    tag_names: ['family-friendly', 'baking'],
    service_area: ['carrboro'],
    contact_email: 'hi@saltrye.test',
    contact_phone: '(919) 555-0123 ext. 4',
    is_published: true,
};

function signInAs(userType: 'VENUE' | 'BUSINESS' | 'LOCAL' | null) {
    vi.mocked(useAuth).mockReturnValue({
        user: userType && { id: 'u', email: 'u@x.test', business_name: '', user_type: userType },
        token: userType && 'jwt',
        isAuthenticated: !!userType,
        isInitializing: false,
        refreshSession,
    } as unknown as ReturnType<typeof useAuth>);
}

beforeEach(() => {
    signInAs('VENUE');
    listBusinesses.mockResolvedValue([bakery]);
});

afterEach(() => {
    cleanup();
    vi.clearAllMocks();
});

describe('PartnersPage', () => {
    it.each([
        [null, 'Sign in required'],
        ['LOCAL', 'Venue accounts only'],
        ['BUSINESS', 'Venue accounts only'],
    ] as const)('explains itself to %s visitors without calling the API', (userType, title) => {
        signInAs(userType);
        renderWithClient(<PartnersPage />);

        expect(screen.getByRole('heading', { name: title })).toBeInTheDocument();
        expect(listBusinesses).not.toHaveBeenCalled();
    });

    it('opens a listing with its contact details', async () => {
        renderWithClient(<PartnersPage />);
        fireEvent.click(await screen.findByRole('button', { name: /Salt & Rye/ }));

        const dialog = within(screen.getByRole('dialog', { name: 'Salt & Rye' }));
        expect(dialog.getByRole('link', { name: 'hi@saltrye.test' })).toHaveAttribute('href', 'mailto:hi@saltrye.test');
        expect(dialog.getByRole('link', { name: '(919) 555-0123 ext. 4' })).toHaveAttribute('href', 'tel:9195550123');
        expect(await dialog.findByText('Carrboro')).toBeInTheDocument();
        expect(dialog.getByText('Family Friendly')).toBeInTheDocument();
        expect(dialog.getByText('baking')).toBeInTheDocument();
    });

    it('hides blank fields', async () => {
        listBusinesses.mockResolvedValue([
            { ...bakery, description: '', tag_names: [], service_area: [], contact_phone: '' },
        ]);
        renderWithClient(<PartnersPage />);
        fireEvent.click(await screen.findByRole('button', { name: /Salt & Rye/ }));

        const dialog = within(screen.getByRole('dialog'));
        expect(dialog.getAllByRole('heading').map(h => h.textContent)).toEqual(['Salt & Rye', 'Get in Touch']);
        expect(dialog.getAllByRole('link')).toHaveLength(1);
    });

    it('sends the filters together and tells no match from an empty directory', async () => {
        listBusinesses.mockResolvedValue([]);
        renderWithClient(<PartnersPage />);
        expect(await screen.findByText('No businesses listed yet')).toBeInTheDocument();
        await screen.findByRole('option', { name: 'Carrboro' });

        fireEvent.change(screen.getByLabelText('Business name'), { target: { value: ' rye ' } });
        fireEvent.change(screen.getByLabelText('Tag'), { target: { value: 'free' } });
        fireEvent.change(screen.getByLabelText('Town served'), { target: { value: 'carrboro' } });

        await waitFor(() => expect(listBusinesses).toHaveBeenLastCalledWith(
            'jwt', { q: 'rye', tag: 'free', service_area: 'carrboro' },
        ));
        expect(await screen.findByText('No businesses match')).toBeInTheDocument();
    });

    it('renews the session when retrying after a failure', async () => {
        listBusinesses.mockRejectedValueOnce(new Error('expired'));
        renderWithClient(<PartnersPage />);
        fireEvent.click(await screen.findByRole('button', { name: 'Try Again' }));

        expect(await screen.findByRole('button', { name: /Salt & Rye/ })).toBeInTheDocument();
        expect(refreshSession).toHaveBeenCalledOnce();
    });
});
