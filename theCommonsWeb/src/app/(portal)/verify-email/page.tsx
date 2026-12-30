import type { Metadata } from 'next';
import { Suspense } from 'react';
import { PortalShell } from '../PortalShell';
import { VerifyEmailResult } from './VerifyEmailResult';

export const metadata: Metadata = {
    title: 'Confirm your email',
    robots: { index: false },
};

export default function VerifyEmailPage() {
    return (
        <PortalShell>
            <Suspense fallback={null}>
                <VerifyEmailResult />
            </Suspense>
        </PortalShell>
    );
}
