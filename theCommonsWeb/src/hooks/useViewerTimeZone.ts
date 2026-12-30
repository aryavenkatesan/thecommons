import { useSyncExternalStore } from 'react';
import { DEFAULT_TIME_ZONE } from '../lib/eventTime';

const subscribe = () => () => {};
const getServerZone = () => DEFAULT_TIME_ZONE;

function getViewerZone(): string {
    const { timeZone } = Intl.DateTimeFormat().resolvedOptions();
    try {
        // Some browsers report a zone ("Etc/Unknown") that they then refuse to format with.
        new Intl.DateTimeFormat('en-US', { timeZone });
        return timeZone || DEFAULT_TIME_ZONE;
    } catch {
        return DEFAULT_TIME_ZONE;
    }
}

// The server can't know the viewer's zone, so server HTML uses Eastern and React
// switches to the browser's zone after hydration, without a mismatch warning.
export function useViewerTimeZone(): string {
    return useSyncExternalStore(subscribe, getViewerZone, getServerZone);
}
