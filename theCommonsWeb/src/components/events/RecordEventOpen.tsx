'use client';

import { useEffect } from 'react';
import { useRecordActivity } from '../../hooks/useRecordActivity';

export function RecordEventOpen({ eventId }: { eventId: string }) {
    const recordActivity = useRecordActivity();
    useEffect(() => {
        recordActivity({ action: 'open', event: eventId });
    }, [recordActivity, eventId]);
    return null;
}
