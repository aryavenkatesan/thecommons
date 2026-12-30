import { resolveRedirect } from './redirect-allowlist';

/**
 * Where the emailed confirmation link lands: the portal's /verify-email page,
 * carrying the app the person came from.
 *
 * Passed to Better Auth as `callbackURL`. It accepts relative paths only from a
 * narrow character set, which excludes the !'()*~ that encodeURIComponent
 * leaves bare, so those are escaped too.
 */
export function verifyEmailPath(redirectTo: string | null): string {
    const destination = resolveRedirect(redirectTo);
    if (destination === '/') return '/verify-email';
    const encoded = encodeURIComponent(destination).replace(
        /[!'()*~]/g,
        c => `%${c.charCodeAt(0).toString(16).toUpperCase()}`,
    );
    return `/verify-email?redirect_to=${encoded}`;
}
