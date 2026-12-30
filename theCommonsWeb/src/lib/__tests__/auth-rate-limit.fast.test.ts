import { beforeAll, describe, expect, it, vi } from 'vitest';

// Runs the real auth config in production mode, where limits are enforced. The
// malformed email is rejected before any database access, so none is needed.
vi.mock('../db', () => ({ db: {} }));

let auth: (typeof import('../auth'))['auth'];

beforeAll(async () => {
    vi.stubEnv('NODE_ENV', 'production');
    vi.stubEnv('TEST', '');
    vi.stubEnv('BETTER_AUTH_SECRET', 'test-only-secret-that-is-long-enough-0123456789');
    ({ auth } = await import('../auth'));
    return () => vi.unstubAllEnvs();
});

function signIn(realIp: string, forwardedFor: string) {
    return auth.handler(
        new Request('http://localhost:3000/api/auth/sign-in/email', {
            method: 'POST',
            headers: {
                'content-type': 'application/json',
                'x-real-ip': realIp,
                'x-forwarded-for': forwardedFor,
            },
            body: JSON.stringify({ email: 'not-an-email', password: 'x' }),
        }),
    );
}

describe('sign-in attempt limit', () => {
    it('counts by X-Real-IP, so a changing X-Forwarded-For does not dodge it', async () => {
        const statuses = [];
        for (let i = 1; i <= 5; i++) {
            statuses.push((await signIn('203.0.113.5', `198.51.100.${i}`)).status);
        }
        expect(statuses).toEqual([400, 400, 400, 429, 429]);

        // A different visitor is unaffected, even with a header the first one used.
        expect((await signIn('203.0.113.6', '198.51.100.1')).status).toBe(400);
    });
});
