import { afterEach, describe, expect, it, vi } from 'vitest';
import { formatEventDate, formatEventTime, toDateTimeInputs } from '../eventTime';

const JAN_2_7PM_EASTERN = new Date('2027-01-03T00:00:00Z');

afterEach(() => vi.unstubAllEnvs());

describe('formatEventDate and formatEventTime', () => {
    it.each([
        ['America/New_York', 'Jan 2', '7:00 PM EST'],
        ['America/Los_Angeles', 'Jan 2', '4:00 PM PST'],
        ['UTC', 'Jan 3', '12:00 AM UTC'],
    ])('formats in %s whatever zone the machine is in', (zone, date, time) => {
        vi.stubEnv('TZ', 'Asia/Tokyo');
        expect(formatEventDate(JAN_2_7PM_EASTERN, 'short', zone)).toBe(date);
        expect(formatEventTime(JAN_2_7PM_EASTERN, zone).replace(/\s/g, ' ')).toBe(time);
    });

    it('follows daylight saving', () => {
        const july = new Date('2027-07-01T23:00:00Z');
        expect(formatEventTime(july, 'America/New_York').replace(/\s/g, ' ')).toBe('7:00 PM EDT');
    });
});

describe('toDateTimeInputs', () => {
    it('keeps an evening event on its own day, and round-trips on save', () => {
        vi.stubEnv('TZ', 'America/New_York');
        const inputs = toDateTimeInputs(JAN_2_7PM_EASTERN);
        expect(inputs).toEqual({ date: '2027-01-02', time: '19:00' });
        expect(new Date(`${inputs.date}T${inputs.time}`)).toEqual(JAN_2_7PM_EASTERN);
    });
});
