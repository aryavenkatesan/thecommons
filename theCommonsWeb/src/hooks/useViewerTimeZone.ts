import { useSyncExternalStore } from 'react';
import { DEFAULT_TIME_ZONE } from '../lib/eventTime';

const subscribe = () => () => {};
const getViewerZone = () => Intl.DateTimeFormat().resolvedOptions().timeZone || DEFAULT_TIME_ZONE;
const getServerZone = () => DEFAULT_TIME_ZONE;

// The server can't know the viewer's zone, so server HTML uses Eastern and React
// switches to the browser's zone after hydration, without a mismatch warning.
export function useViewerTimeZone(): string {
    return useSyncExternalStore(subscribe, getViewerZone, getServerZone);
}
