import { betterAuth } from 'better-auth';
import { drizzleAdapter } from 'better-auth/adapters/drizzle';
import { nextCookies } from 'better-auth/next-js';
import { jwt } from 'better-auth/plugins';
import { sql } from 'drizzle-orm';
import { db } from './db';
import * as schema from './auth-schema';
import { sendEmail } from './send-email';

const BASE_TRUSTED_ORIGINS = [
    'https://thecommons.town',
    'https://www.thecommons.town',
    'https://broadcast.thecommons.town',
    'http://localhost:3000',
    'http://localhost:5173',
];

const extraOrigins = (process.env.BETTER_AUTH_TRUSTED_ORIGINS ?? '')
    .split(',')
    .map((o) => o.trim())
    .filter(Boolean);

// Better Auth's own trustedOrigins list only governs internal origin/redirect
// validation — it does not emit Access-Control-Allow-* response headers.
// Cross-origin callers (broadcastWeb, in dev or prod) need those set
// explicitly; see the route handler in app/api/auth/[...all]/route.ts.
export const TRUSTED_ORIGINS = [...BASE_TRUSTED_ORIGINS, ...extraOrigins];

const VERIFICATION_LINK_HOURS = 24;

const cookieDomain = process.env.BETTER_AUTH_COOKIE_DOMAIN;

export const auth = betterAuth({
    baseURL: process.env.BETTER_AUTH_URL ?? 'http://localhost:3000',
    secret: process.env.BETTER_AUTH_SECRET,
    trustedOrigins: TRUSTED_ORIGINS,
    database: drizzleAdapter(db, {
        provider: 'pg',
        schema: {
            user: schema.user,
            session: schema.session,
            account: schema.account,
            verification: schema.verification,
            jwks: schema.jwks,
        },
    }),
    // Neon pre-creates neon_auth.user.id as a real UUID column. Better Auth's
    // ID generator only reads advanced.database.generateId (not advanced.generateId).
    // cookieDomain is only set in prod (.thecommons.town); in dev it is unset so
    // cookies remain localhost-scoped and SameSite=Lax (the better-auth default).
    advanced: {
        // Attempt limits count per visitor address. Better Auth defaults to
        // X-Forwarded-For, whose first entry the visitor can invent, so a new value
        // per request dodged the limit. nginx overwrites X-Real-IP on every request
        // (deploy/nginx/thecommons.conf); backend/settings/prod.py trusts it too.
        // No fallback header: that would reopen the hole.
        ipAddress: { ipAddressHeaders: ['x-real-ip'] },
        database: { generateId: 'uuid' },
        ...(cookieDomain
            ? {
                  crossSubDomainCookies: { enabled: true, domain: cookieDomain },
                  defaultCookieAttributes: { sameSite: 'none', secure: true, partitioned: false },
              }
            : {}),
    },
    // Better Auth's own defaults, restated so they are visible here (window in
    // seconds). Enforced in production builds only. Counts live in this process's
    // memory, which is right while there is one nextjs container; running more
    // needs shared storage, or each container allows the full limit.
    rateLimit: {
        customRules: {
            '/sign-in/email': { window: 10, max: 3 },
            '/sign-up/email': { window: 10, max: 3 },
            '/request-password-reset': { window: 60, max: 3 },
            '/send-verification-email': { window: 60, max: 3 },
        },
    },
    emailAndPassword: {
        enabled: true,
        autoSignIn: true,
        // Suite 39: Suite 38 made accounts password-required and removed
        // passwordless sign-in, stranding pre-existing passwordless accounts.
        // This is the rollover path back to a usable account. Better Auth responds
        // with a neutral "check your email" message whether or not the account
        // exists, and sendEmail never throws, so a Brevo failure stays in the logs.
        sendResetPassword: async ({ user, url }) => {
            await sendEmail({
                label: 'sendResetPassword',
                to: user.email,
                subject: 'Reset your Commons password',
                html:
                    '<p>Someone requested a password reset for your Commons account.</p>' +
                    `<p><a href="${url}">${url}</a></p>` +
                    '<p>If you did not request this, you can safely ignore this email — ' +
                    'your password will not change.</p>',
            });
        },
    },
    // Every new account is sent a confirmation link, but nothing is withheld until it
    // is opened: `emailAndPassword.requireEmailVerification` is deliberately unset.
    // Setting it would lock out every existing account that never confirmed, so it
    // must wait until these emails are known to arrive.
    emailVerification: {
        sendOnSignUp: true,
        autoSignInAfterVerification: true,
        expiresIn: VERIFICATION_LINK_HOURS * 60 * 60,
        // Deliberately not awaited: sign-up runs inside a DB transaction, and a slow
        // email provider must not hold up or fail account creation.
        sendVerificationEmail: async ({ user, url }) => {
            void sendEmail({
                label: 'sendVerificationEmail',
                to: user.email,
                subject: 'Confirm your email for The Commons',
                html:
                    '<p>Please confirm this is your email address for The Commons.</p>' +
                    `<p><a href="${url}">Confirm my email</a></p>` +
                    `<p>The link works for ${VERIFICATION_LINK_HOURS} hours. If you did not create ` +
                    'an account, do not open it; you can ignore this email.</p>',
            });
        },
    },
    // Google sign-in temporarily disabled — revisit later. It returned
    // `invalid_code` and bypassed user-type selection during signup.
    // socialProviders: {
    //     google: {
    //         clientId: process.env.GOOGLE_CLIENT_ID!,
    //         clientSecret: process.env.GOOGLE_CLIENT_SECRET!,
    //     },
    // },
    user: {
        additionalFields: {
            user_type: {
                type: 'string',
                required: false,
                defaultValue: 'LOCAL',
                input: true,
            },
        },
    },
    plugins: [jwt(), nextCookies()],
    databaseHooks: {
        user: {
            create: {
                after: async (createdUser) => {
                    const userType =
                        (createdUser as { user_type?: string }).user_type ?? 'LOCAL';
                    // This mirror INSERT must never block account creation: Better Auth
                    // runs this hook inside the signup transaction, so a throw here
                    // would roll back the just-inserted `account` credential row and
                    // leave a `user` with no way to sign in. ON CONFLICT DO NOTHING
                    // guards duplicate mirror rows; the try/catch guards everything
                    // else (schema/column drift, etc). A user may transiently exist
                    // without an events_userprofile row; Django creates it on their first
                    // profile request (UserProfile.for_user).
                    // NB: `events_userprofile` is correct despite UserProfile now living
                    // in the `accounts` app — suite 41 moved it with SeparateDatabaseAndState
                    // (state-only), so backendServer/accounts/models.py:143-144 still pins
                    // `db_table = "events_userprofile"`. The physical table was never renamed.
                    try {
                        await db.execute(sql`
                            INSERT INTO public.events_userprofile (uuid, user_id, user_type, primary_city, address, email_preference)
                            VALUES (gen_random_uuid(), ${createdUser.id}, ${userType}, '', '', 'NEVER')
                            ON CONFLICT DO NOTHING
                        `);
                    } catch (err) {
                        console.error(
                            `[auth] failed to mirror events_userprofile for user ${createdUser.id}:`,
                            err,
                        );
                    }
                },
            },
        },
    },
});
