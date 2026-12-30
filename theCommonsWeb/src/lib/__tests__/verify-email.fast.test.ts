import { describe, expect, it } from 'vitest';
import { verifyEmailPath } from '../verify-email';

// Better Auth 1.6's rule for relative callback URLs (auth/trusted-origins.mjs).
const BETTER_AUTH_RELATIVE = /^\/(?!\/|\\|%2f|%5c)[\w\-.+/@]*(?:\?[\w\-.+/=&%@]*)?$/;

describe('verifyEmailPath', () => {
    it('carries an allowed return address', () => {
        const path = verifyEmailPath('https://broadcast.thecommons.town/new?a=1&b=2');
        const params = new URL(path, 'https://auth.thecommons.town').searchParams;
        expect(params.get('redirect_to')).toBe('https://broadcast.thecommons.town/new?a=1&b=2');
    });

    it('drops an address outside the allowlist', () => {
        expect(verifyEmailPath('https://evil.com')).toBe('/verify-email');
        expect(verifyEmailPath(null)).toBe('/verify-email');
    });

    it('only produces URLs Better Auth accepts', () => {
        expect(verifyEmailPath("/events?q=(it's)~*!")).toMatch(BETTER_AUTH_RELATIVE);
    });
});
