'use client';

import { useEffect, useState } from 'react';
import { useAuth } from '../../hooks/useAuth';
import { useMessageStack } from '../../hooks/useMessageStack';
import { requestVerificationLink } from '../../services/verificationService';
import { Button } from '../ui/Button';

const MESSAGE_ID = 'verify-email';

/** Asks signed-in people with an unconfirmed address to confirm it. Never blocks anything. */
export function VerifyEmailPusher() {
    const { user } = useAuth();
    const { push, dismiss } = useMessageStack();
    const unverifiedEmail = user && !user.email_verified ? user.email : null;

    useEffect(() => {
        if (!unverifiedEmail) return;
        push({ id: MESSAGE_ID, content: <VerifyEmailNotice email={unverifiedEmail} /> });
        return () => dismiss(MESSAGE_ID);
    }, [unverifiedEmail, push, dismiss]);

    return null;
}

function VerifyEmailNotice({ email }: { email: string }) {
    const [status, setStatus] = useState<'idle' | 'sending' | 'sent'>('idle');
    const [error, setError] = useState<string | null>(null);

    async function send(e: React.MouseEvent) {
        // A click anywhere on the banner dismisses it.
        e.stopPropagation();
        setStatus('sending');
        const { pathname, search } = window.location;
        const problem = await requestVerificationLink(email, pathname + search);
        setError(problem);
        setStatus(problem ? 'idle' : 'sent');
    }

    return (
        <p className="text-xs sm:text-sm text-center" role="status">
            {status === 'sent' ? (
                <>
                    Link requested for <strong className="break-all">{email}</strong>. If it
                    doesn&rsquo;t arrive in a few minutes, check your spam folder.
                </>
            ) : (
                <>
                    {error ?? (
                        <>
                            Please confirm your email, <strong className="break-all">{email}</strong>.
                            Can&rsquo;t find our message? Check your spam folder.
                        </>
                    )}{' '}
                    <Button
                        variant="link"
                        className="text-xs sm:text-sm"
                        onClick={send}
                        disabled={status === 'sending'}
                    >
                        {status === 'sending' ? 'Sending…' : 'Send a new link'}
                    </Button>
                </>
            )}
        </p>
    );
}
