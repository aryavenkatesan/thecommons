import { authClient } from '../lib/auth-client';
import { verifyEmailPath } from '../lib/verify-email';

/** Email a fresh confirmation link. Resolves to an error message, or null once requested. */
export async function requestVerificationLink(
    email: string,
    redirectTo: string | null,
): Promise<string | null> {
    try {
        const { error } = await authClient.sendVerificationEmail({
            email,
            callbackURL: verifyEmailPath(redirectTo),
        });
        if (!error) return null;
        if (error.status === 429) {
            return 'You have asked for several links already. Please wait a minute and try again.';
        }
    } catch {
        // Network failure: same advice as any other unexpected error.
    }
    return 'We could not send the link. Please try again.';
}
