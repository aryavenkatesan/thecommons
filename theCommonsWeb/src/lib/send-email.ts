/**
 * Send one transactional email through Brevo's REST API (the same provider
 * events/email_service.py uses on the backend).
 *
 * Best-effort: never throws. Callers are Better Auth hooks, where a provider
 * failure must not surface as a request error.
 *
 * `label` names the calling flow in the logs.
 */
export async function sendEmail({
    label,
    to,
    subject,
    html,
}: {
    label: string;
    to: string;
    subject: string;
    html: string;
}): Promise<void> {
    const apiKey = process.env.BREVO_API_KEY;
    if (!apiKey) {
        console.error(`[auth] ${label}: BREVO_API_KEY is not set — cannot send email`);
        return;
    }
    try {
        const res = await fetch('https://api.brevo.com/v3/smtp/email', {
            method: 'POST',
            headers: {
                'api-key': apiKey,
                'content-type': 'application/json',
            },
            signal: AbortSignal.timeout(10_000),
            body: JSON.stringify({
                sender: {
                    name: 'The Commons',
                    // Must be a Brevo-validated sender — either a verified address or
                    // one at an authenticated domain (thecommons.town was authenticated
                    // 2026-08-17). An unvalidated sender is rejected downstream and
                    // silently dropped; see the res.ok note below.
                    email: process.env.DIGEST_FROM_EMAIL ?? 'digest@thecommons.town',
                },
                to: [{ email: to }],
                subject,
                htmlContent: html,
            }),
        });
        // A 2xx here means Brevo *accepted* the message, not that it sent it.
        // Rejections (unvalidated sender, blocked recipient) happen later during
        // async processing and never surface on this response — on 2026-08-17 every
        // reset email was being dropped for an unvalidated sender while this branch
        // stayed silent. So log the messageId on success too: it's the only handle
        // for correlating a request against Brevo's event log, which is where the
        // real outcome lives (GET /v3/smtp/statistics/events?email=<recipient>).
        if (!res.ok) {
            console.error(`[auth] ${label}: Brevo send failed`, res.status, await res.text());
        } else {
            const { messageId } = (await res.json().catch(() => ({}))) as { messageId?: string };
            console.info(`[auth] ${label}: Brevo accepted message`, messageId ?? '(no id)');
        }
    } catch (err) {
        console.error(`[auth] ${label}: Brevo send threw`, err);
    }
}
