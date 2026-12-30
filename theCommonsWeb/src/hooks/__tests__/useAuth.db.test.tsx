import { createElement, type ReactNode } from 'react';
import { act, renderHook, waitFor } from '@testing-library/react';
import { QueryClientProvider } from '@tanstack/react-query';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { makeTestQueryClient } from '../../../vitest.setup';
import { AuthProvider, useAuth } from '../useAuth';
import { authClient } from '../../lib/auth-client';

vi.mock('../../lib/auth-client', () => ({
    authClient: {
        getSession: vi.fn(),
        signOut: vi.fn(),
        signIn: { email: vi.fn() },
        signUp: { email: vi.fn() },
    },
}));

const getSession = vi.mocked(authClient.getSession);

function wrapper({ children }: { children: ReactNode }) {
    const client = makeTestQueryClient();
    return createElement(
        QueryClientProvider,
        { client },
        createElement(AuthProvider, null, children),
    );
}

let fetchMock: ReturnType<typeof vi.fn>;

function setFetch(handler: (url: string) => Response | Promise<Response>) {
    fetchMock = vi.fn((input: RequestInfo | URL) => Promise.resolve(handler(String(input))));
    vi.stubGlobal('fetch', fetchMock);
}

afterEach(() => {
    vi.unstubAllGlobals();
    vi.clearAllMocks();
});

beforeEach(() => {
    getSession.mockResolvedValue({
        data: { user: { id: 'u1', email: 'session@x.com', name: 'Session Name' } },
    } as never);
});

describe('useAuth', () => {
    it('hydrates the Django profile on the happy path', async () => {
        setFetch(url => {
            if (url.includes('/api/auth/token')) {
                return { ok: true, json: async () => ({ token: 'jwt123' }) } as Response;
            }
            if (url.includes('/events/me/profile')) {
                return {
                    ok: true,
                    json: async () => ({
                        id: 'u1',
                        email: 'profile@x.com',
                        business_name: 'Biz Co',
                        user_type: 'BUSINESS',
                    }),
                } as Response;
            }
            throw new Error(`Unmocked fetch: ${url}`);
        });

        const { result } = renderHook(() => useAuth(), { wrapper });

        await waitFor(() => expect(result.current.isInitializing).toBe(false));

        expect(result.current.isAuthenticated).toBe(true);
        expect(result.current.token).toBe('jwt123');
        expect(result.current.user).toMatchObject({
            email: 'profile@x.com',
            business_name: 'Biz Co',
            user_type: 'BUSINESS',
        });
    });

    it('stays logged out without throwing when the JWT fetch fails', async () => {
        setFetch(url => {
            if (url.includes('/api/auth/token')) {
                return { ok: false, status: 401, json: async () => ({}) } as Response;
            }
            throw new Error(`Unexpected fetch after failed token: ${url}`);
        });

        const { result } = renderHook(() => useAuth(), { wrapper });

        await waitFor(() => expect(result.current.isInitializing).toBe(false));

        expect(result.current.isAuthenticated).toBe(false);
        expect(result.current.user).toBeNull();
        expect(result.current.token).toBeNull();
    });

    describe('signup digest opt-in', () => {
        const payload = { email: 'new@x.com', password: 'password1' };

        async function signUp(weekly_digest: boolean, patchStatus = 200) {
            getSession.mockResolvedValue({ data: null } as never);
            vi.mocked(authClient.signUp.email).mockResolvedValue({
                data: { user: { id: 'u2', email: 'new@x.com' } },
                error: null,
            } as never);
            // Whether the page already counted as signed in when each request went out.
            const signedInDuringPatch: boolean[] = [];
            const { result } = renderHook(() => useAuth(), { wrapper });
            setFetch(url => {
                if (url.includes('/api/auth/token')) return Response.json({ token: 'jwt2' });
                if (url.endsWith('/auth/me')) {
                    signedInDuringPatch.push(result.current.isAuthenticated);
                    return Response.json({}, { status: patchStatus });
                }
                return Response.json({ email: 'new@x.com', user_type: 'LOCAL' });
            });
            await waitFor(() => expect(result.current.isInitializing).toBe(false));
            await act(async () => {
                await result.current.signup({ ...payload, weekly_digest });
            });
            const patches = fetchMock.mock.calls.filter(([url]) => String(url).endsWith('/auth/me'));
            return { result, patches, signedInDuringPatch };
        }

        it('subscribes before the page becomes signed in and navigates away', async () => {
            const { patches, signedInDuringPatch } = await signUp(true);
            expect(patches).toHaveLength(1);
            expect(patches[0][1]).toMatchObject({
                method: 'PATCH',
                headers: { Authorization: 'Bearer jwt2' },
                body: JSON.stringify({ email_preference: 'WEEKLY' }),
            });
            expect(signedInDuringPatch).toEqual([false]);
        });

        it('does not touch the subscription when the box is left unticked', async () => {
            const { patches } = await signUp(false);
            expect(patches).toHaveLength(0);
        });

        it('still signs the person in when subscribing fails', async () => {
            const log = vi.spyOn(console, 'error').mockImplementation(() => {});
            const { result } = await signUp(true, 404);
            expect(result.current.isAuthenticated).toBe(true);
            expect(log).toHaveBeenCalledOnce();
            log.mockRestore();
        });
    });
});
