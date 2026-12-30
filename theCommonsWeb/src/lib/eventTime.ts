// The one place event dates and times are turned into text. Events are stored as
// UTC instants, so every format below names its time zone explicitly: leaving it
// out uses the zone of whichever machine is running, which on the server is UTC.

// Events are all in the NC Triangle. Used wherever the viewer's zone is unknown.
export const DEFAULT_TIME_ZONE = 'America/New_York';

const DATE_FORMATS = {
    short: { month: 'short', day: 'numeric' },
    full: { weekday: 'long', year: 'numeric', month: 'long', day: 'numeric' },
} satisfies Record<string, Intl.DateTimeFormatOptions>;

export type EventDateFormat = keyof typeof DATE_FORMATS;

export function formatEventDate(date: Date, format: EventDateFormat, timeZone: string): string {
    return date.toLocaleDateString('en-US', { ...DATE_FORMATS[format], timeZone });
}

// Names the zone ("7:00 PM EST") because a viewer may not be where the event is.
export function formatEventTime(date: Date, timeZone: string): string {
    return date.toLocaleTimeString('en-US', {
        hour: 'numeric',
        minute: '2-digit',
        timeZone,
        timeZoneName: 'short',
    });
}

// Values for <input type="date"> and <input type="time">, both in the browser's
// own zone, matching how `new Date(`${date}T${time}`)` reads them back on save.
export function toDateTimeInputs(date: Date): { date: string; time: string } {
    const pad = (n: number) => String(n).padStart(2, '0');
    return {
        date: `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`,
        time: `${pad(date.getHours())}:${pad(date.getMinutes())}`,
    };
}
