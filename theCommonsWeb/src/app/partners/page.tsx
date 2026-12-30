'use client';

import { useCallback, useState, type ReactNode } from 'react';
import Link from 'next/link';
import { keepPreviousData, useQuery } from '@tanstack/react-query';
import { PartnerDetail } from '../../components/partners/PartnerDetail';
import { PartnerRow } from '../../components/partners/PartnerRow';
import { Button } from '../../components/ui/Button';
import { Input } from '../../components/ui/Input';
import { Modal } from '../../components/ui/Modal';
import { Select } from '../../components/ui/Select';
import { FILTER_TAGS } from '../../constants/tags';
import { useAuth } from '../../hooks/useAuth';
import { useDebouncedValue } from '../../hooks/useDebouncedValue';
import { useTowns } from '../../hooks/useTowns';
import type { BusinessProfile } from '../../models/businessModels';
import { getBusinesses } from '../../services/businessService';

const SEARCH_DELAY_MS = 300;
const DIRECTORY_STALE_MS = 60_000;

function tagLabel(name: string): string {
    return FILTER_TAGS.find(tag => tag.id === name)?.label ?? name;
}

function Notice({ title, children }: { title: string; children: ReactNode }) {
    return (
        <main id="main-content" className="max-w-[720px] mx-auto px-4 py-8">
            <div className="border-2 border-[var(--color-border)] p-6 text-center">
                <h1 className="text-base font-bold mb-2">{title}</h1>
                <p className="text-sm text-[var(--color-text-muted)] mb-4">{children}</p>
                <Link href="/" className="text-xs uppercase tracking-wider font-bold hover:text-[var(--color-accent)] transition-colors">
                    &larr; Return to Feed
                </Link>
            </div>
        </main>
    );
}

export default function PartnersPage() {
    const { user, token, isAuthenticated, isInitializing, refreshSession } = useAuth();
    const [search, setSearch] = useState('');
    const [tag, setTag] = useState('');
    const [town, setTown] = useState('');
    const [selected, setSelected] = useState<BusinessProfile | null>(null);
    const closeDetail = useCallback(() => setSelected(null), []);

    const q = useDebouncedValue(search.trim(), SEARCH_DELAY_MS);
    const filters = { q, tag, service_area: town };
    const isVenue = user?.user_type === 'VENUE';

    const directoryQuery = useQuery({
        queryKey: ['businesses', token, filters],
        queryFn: () => getBusinesses(token!, filters),
        enabled: !!token && isVenue,
        placeholderData: keepPreviousData,
        staleTime: DIRECTORY_STALE_MS,
    });
    const businesses = directoryQuery.data ?? [];

    const { data: towns = [] } = useTowns();
    const townNames = (slugs: string[]) =>
        slugs.map(slug => towns.find(t => t.slug === slug)?.name ?? slug);

    const hasFilters = !!(search.trim() || tag || town);

    function clearFilters() {
        setSearch('');
        setTag('');
        setTown('');
    }

    // The sign-in token is short-lived, so a page left open fails until it is
    // renewed; refetching alone would repeat the same failure.
    async function retry() {
        await refreshSession();
        directoryQuery.refetch();
    }

    if (isInitializing) {
        return (
            <main id="main-content" className="max-w-[720px] mx-auto px-4 py-8">
                <div className="skeleton-block h-8 w-48 mb-4" />
                <div className="skeleton-block h-4 w-full mb-2" />
                <div className="skeleton-block h-4 w-3/4" />
            </main>
        );
    }

    if (!isAuthenticated) {
        return (
            <Notice title="Sign in required">
                Find Partners helps venues reach local businesses. Log in with a venue account to browse it.
            </Notice>
        );
    }

    if (!isVenue) {
        return (
            <Notice title="Venue accounts only">
                {user?.user_type === 'BUSINESS' ? (
                    <>
                        Find Partners is where venues look for local businesses. To appear in it, publish
                        your listing from your <Link href="/dashboard">dashboard</Link>.
                    </>
                ) : (
                    'Find Partners is where venues look for local businesses, so it is only open to venue accounts.'
                )}
            </Notice>
        );
    }

    return (
        <>
            <main id="main-content" className="max-w-[720px] mx-auto px-4 py-8">
                <header className="mb-6 border-b-2 border-[var(--color-border)] pb-4">
                    <h1
                        className="font-black tracking-tight leading-none mb-1"
                        style={{ fontSize: 'clamp(2rem, 5vw, 3rem)', fontFamily: 'var(--font-headline)' }}
                    >
                        Find Partners
                    </h1>
                    <p className="text-sm italic text-[var(--color-text-muted)]">
                        Local businesses to work with on your next event.
                    </p>
                </header>

                <search className="grid gap-4 sm:grid-cols-3 mb-6">
                    <Input
                        label="Business name"
                        type="search"
                        value={search}
                        onChange={e => setSearch(e.target.value)}
                        placeholder="e.g. catering"
                    />
                    <Select label="Tag" value={tag} onChange={e => setTag(e.target.value)}>
                        <option value="">All tags</option>
                        {FILTER_TAGS.map(t => <option key={t.id} value={t.id}>{t.label}</option>)}
                    </Select>
                    <Select label="Town served" value={town} onChange={e => setTown(e.target.value)}>
                        <option value="">All towns</option>
                        {towns.map(t => <option key={t.slug} value={t.slug}>{t.name}</option>)}
                    </Select>
                </search>

                <div className="flex items-baseline justify-between gap-4 min-h-6 mb-2">
                    <p className="text-xs uppercase tracking-wider text-[var(--color-text-muted)]" role="status">
                        {directoryQuery.isSuccess && businesses.length > 0 &&
                            `${businesses.length} ${businesses.length === 1 ? 'business' : 'businesses'}`}
                    </p>
                    {hasFilters && <Button variant="link" onClick={clearFilters}>Clear filters</Button>}
                </div>

                {directoryQuery.isError ? (
                    <div className="border border-[var(--color-accent)] p-6 text-center" role="alert">
                        <p className="text-sm text-[var(--color-accent)] mb-3">
                            We couldn&rsquo;t load the directory.
                        </p>
                        <Button size="sm" onClick={retry}>Try Again</Button>
                    </div>
                ) : directoryQuery.isPending ? (
                    <div className="space-y-2" aria-label="Loading businesses">
                        {[1, 2, 3].map(i => <div key={i} className="skeleton-block h-20 w-full" />)}
                    </div>
                ) : businesses.length === 0 ? (
                    <div className="border border-[var(--color-border-light)] p-6 text-center">
                        <p className="font-bold mb-1">
                            {hasFilters ? 'No businesses match' : 'No businesses listed yet'}
                        </p>
                        <p className="text-sm text-[var(--color-text-muted)]">
                            {hasFilters
                                ? 'Try a different name, tag or town.'
                                : 'Local businesses will appear here as they publish their listings.'}
                        </p>
                    </div>
                ) : (
                    <ul className={`list-none p-0 m-0 border-t border-[var(--color-border)] ${
                        directoryQuery.isPlaceholderData ? 'opacity-60' : ''
                    }`}>
                        {businesses.map(business => (
                            <PartnerRow
                                key={business.uuid}
                                name={business.business_name}
                                description={business.description}
                                towns={townNames(business.service_area)}
                                tags={business.tag_names.map(tagLabel)}
                                onOpen={() => setSelected(business)}
                            />
                        ))}
                    </ul>
                )}
            </main>

            <Modal isOpen={!!selected} onClose={closeDetail} title={
                <span className="[overflow-wrap:anywhere]">{selected?.business_name}</span>
            }>
                {selected && (
                    <PartnerDetail
                        description={selected.description}
                        towns={townNames(selected.service_area)}
                        tags={selected.tag_names.map(tagLabel)}
                        email={selected.contact_email}
                        phone={selected.contact_phone}
                    />
                )}
            </Modal>
        </>
    );
}
