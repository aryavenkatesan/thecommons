import type { ReactNode } from 'react';
import { Badge } from '../ui/Badge';

interface PartnerDetailProps {
    description: string;
    towns: string[];
    tags: string[];
    email: string;
    phone: string;
}

const HEADING_CLASS =
    'text-xs uppercase tracking-[0.2em] font-black text-[var(--color-accent)] border-b border-[var(--color-border-light)] pb-1 mb-2';

const CONTACT_CLASS = 'text-lg font-bold break-words';

// The phone field is free text, so an extension has to be dropped rather than
// dialled as extra digits, and text with no number in it gets no link.
function phoneHref(phone: string): string | null {
    const digits = phone.split(/[a-z#]/i)[0].replace(/[^\d+]/g, '');
    return digits ? `tel:${digits}` : null;
}

function DetailSection({ title, children }: { title: string; children: ReactNode }) {
    return (
        <section className="mb-6 last:mb-0">
            <h3 className={HEADING_CLASS}>{title}</h3>
            {children}
        </section>
    );
}

export function PartnerDetail({ description, towns, tags, email, phone }: PartnerDetailProps) {
    const telHref = phoneHref(phone);

    return (
        <>
            <section className="border-2 border-[var(--color-border)] p-4 mb-6">
                <h3 className={HEADING_CLASS}>Get in Touch</h3>
                {!email && !phone && (
                    <p className="text-sm text-[var(--color-text-muted)]">
                        This business hasn&rsquo;t added contact details yet.
                    </p>
                )}
                {email && (
                    <p>
                        <a href={`mailto:${email}`} className={CONTACT_CLASS}>{email}</a>
                    </p>
                )}
                {phone && (
                    <p>
                        {telHref
                            ? <a href={telHref} className={CONTACT_CLASS}>{phone}</a>
                            : <span className={CONTACT_CLASS}>{phone}</span>}
                    </p>
                )}
            </section>

            {description && (
                <DetailSection title="About">
                    <p className="leading-relaxed whitespace-pre-line break-words">{description}</p>
                </DetailSection>
            )}
            {towns.length > 0 && (
                <DetailSection title="Service Area">
                    <p>{towns.join(', ')}</p>
                </DetailSection>
            )}
            {tags.length > 0 && (
                <DetailSection title="Tags">
                    <div className="flex flex-wrap gap-1.5">
                        {tags.map(tag => <Badge key={tag}>{tag}</Badge>)}
                    </div>
                </DetailSection>
            )}
        </>
    );
}
