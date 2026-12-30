export type UserType = 'LOCAL' | 'BUSINESS' | 'VENUE';

export interface AuthUser {
    id: string;
    email: string;
    business_name: string;
    user_type: UserType;
    email_verified: boolean;
}

export interface LoginPayload {
    email: string;
    password: string;
}

export interface SignupPayload {
    email: string;
    password: string;
    user_type?: UserType;
    /** Where the emailed confirmation link lands. */
    callbackURL?: string;
    /** The person ticked "Send me the weekly digest". */
    weekly_digest?: boolean;
}
