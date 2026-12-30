'use client';

import { useEffect, useState } from 'react';
import Link from 'next/link';
import { useSearchParams } from 'next/navigation';
import { useSession } from '../../../lib/auth-client';
import { resolveRedirect } from '../../../lib/redirect-allowlist';
import { Input } from '../../../components/ui/Input';
import { Button } from '../../../components/ui/Button';
import { requestVerificationLink } from '../../../services/verificationService';

const RETURN_DELAY_MS = 2500;

/**
 * Landing page for the emailed confirmation link. Better Auth has already
 * checked the token and redirected here, adding `error` if it was no good.
 * "Confirmed" is read from the session, never assumed from a missing error.
 */
export function VerifyEmailResult() {
    const searchParams = useSearchParams();
    const redirectTo = searchParams.get('redirect_to');
    const linkFailed = searchParams.has('error');
    const destination = resolveRedirect(redirectTo);

    const { data: session, isPending } = useSession();
    const isConfirmed = session?.user.emailVerified === true;

    useEffect(() => {
        if (!isConfirmed) return;
        const id = setTimeout(() => {
            window.location.href = destination;
        }, RETURN_DELAY_MS);
        return () => clearTimeout(id);
    }, [isConfirmed, destination]);

    if (isPending) {
        return <p role="status">One moment…</p>;
    }

    if (isConfirmed) {
        return (
            <div className="space-y-4" role="status">
                <h2 className="mb-0 text-2xl">Email confirmed</h2>
                <p>Thank you. You&rsquo;re signed in, and we&rsquo;re taking you back now.</p>
                <p className="text-sm italic">
                    {/* A plain anchor: the destination may be another app. */}
                    <a href={destination} className="portal-link">
                        Continue
                    </a>
                </p>
            </div>
        );
    }

    if (linkFailed) {
        return <RequestNewLink knownEmail={session?.user.email} redirectTo={redirectTo} />;
    }

    const signInHref = redirectTo
        ? `/signin?redirect_to=${encodeURIComponent(redirectTo)}`
        : '/signin';
    return (
        <div className="space-y-4">
            <h2 className="mb-0 text-2xl">Confirm your email</h2>
            <p>Open the link in the email we sent you, or sign in to continue.</p>
            <p className="text-sm italic">
                <Link href={signInHref} className="portal-link">
                    Go to sign in
                </Link>
            </p>
        </div>
    );
}

function RequestNewLink({
    knownEmail,
    redirectTo,
}: {
    knownEmail?: string;
    redirectTo: string | null;
}) {
    const [email, setEmail] = useState(knownEmail ?? '');
    const [error, setError] = useState<string | null>(null);
    const [sent, setSent] = useState(false);
    const [isSending, setIsSending] = useState(false);

    async function submit(e: React.FormEvent) {
        e.preventDefault();
        setIsSending(true);
        setSent(false);
        const problem = await requestVerificationLink(email.trim(), redirectTo);
        setError(problem);
        setSent(!problem);
        setIsSending(false);
    }

    return (
        <form onSubmit={submit} className="space-y-6">
            <h2 className="mb-0 text-2xl">That link didn&rsquo;t work</h2>
            <p>It may have expired. We can email you a new one.</p>

            {error && (
                <div
                    className="p-2 border-2 border-[var(--color-accent)] text-[var(--color-accent)] text-sm font-bold"
                    role="alert"
                >
                    {error}
                </div>
            )}
            {sent && (
                <div className="p-2 border border-[var(--color-border)] text-sm" role="status">
                    If that address still needs confirming, a new link is on its way. Check your
                    spam folder too.
                </div>
            )}

            <Input
                label="Email"
                type="email"
                autoComplete="email"
                required
                readOnly={!!knownEmail}
                value={email}
                onChange={e => setEmail(e.target.value)}
            />
            <div className="pt-2">
                <Button
                    type="submit"
                    variant="primary"
                    className="portal-submit"
                    disabled={isSending}
                >
                    {isSending ? 'Sending…' : 'Send a New Link'}
                </Button>
            </div>
        </form>
    );
}
