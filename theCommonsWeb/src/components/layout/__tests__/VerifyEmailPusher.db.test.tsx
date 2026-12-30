import { fireEvent, render, screen } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { MessageStackProvider } from '../../../hooks/useMessageStack';
import { useAuth } from '../../../hooks/useAuth';
import { requestVerificationLink } from '../../../services/verificationService';
import { MessageStackBanner } from '../MessageStackBanner';
import { VerifyEmailPusher } from '../VerifyEmailPusher';

vi.mock('../../../hooks/useAuth', () => ({ useAuth: vi.fn() }));
vi.mock('../../../services/verificationService', () => ({ requestVerificationLink: vi.fn() }));

function renderFor(user: { email: string; email_verified: boolean } | null) {
    vi.mocked(useAuth).mockReturnValue({ user } as ReturnType<typeof useAuth>);
    return render(
        <MessageStackProvider>
            <MessageStackBanner />
            <VerifyEmailPusher />
        </MessageStackProvider>,
    );
}

describe('VerifyEmailPusher', () => {
    beforeEach(() => vi.clearAllMocks());

    it('stays quiet when signed out or already confirmed', () => {
        renderFor(null).unmount();
        renderFor({ email: 'a@example.com', email_verified: true });
        expect(screen.queryByText(/confirm your email/i)).toBeNull();
    });

    it('sends a new link without closing the notice', async () => {
        vi.mocked(requestVerificationLink).mockResolvedValue(null);
        renderFor({ email: 'a@example.com', email_verified: false });
        fireEvent.click(screen.getByRole('button', { name: 'Send a new link' }));
        expect(await screen.findByText(/Link requested for/)).toBeTruthy();
        expect(requestVerificationLink).toHaveBeenCalledWith('a@example.com', '/');
    });

    it('shows the reason when a link could not be sent', async () => {
        vi.mocked(requestVerificationLink).mockResolvedValue('Please wait a minute.');
        renderFor({ email: 'a@example.com', email_verified: false });
        fireEvent.click(screen.getByRole('button', { name: 'Send a new link' }));
        expect(await screen.findByText(/Please wait a minute/)).toBeTruthy();
    });
});
