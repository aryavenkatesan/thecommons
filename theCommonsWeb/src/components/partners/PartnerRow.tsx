import { Badge } from '../ui/Badge';

interface PartnerRowProps {
    name: string;
    description: string;
    towns: string[];
    tags: string[];
    onOpen: () => void;
}

export function PartnerRow({ name, description, towns, tags, onOpen }: PartnerRowProps) {
    return (
        <li className="border-b border-[var(--color-border-light)]">
            <button
                type="button"
                onClick={onOpen}
                className="group block w-full text-left py-3 px-1 cursor-pointer hover:bg-[var(--color-bg-alt)] transition-colors"
            >
                {towns.length > 0 && (
                    <span className="block text-xs uppercase tracking-wider text-[var(--color-accent)] font-bold mb-1">
                        {towns.join(' · ')}
                    </span>
                )}
                <span className="block text-base font-bold leading-snug mb-1 break-words group-hover:text-[var(--color-accent)] transition-colors">
                    {name}
                </span>
                {description && (
                    <span className="text-sm text-[var(--color-text-muted)] line-clamp-2 break-words mb-2">
                        {description}
                    </span>
                )}
                {tags.length > 0 && (
                    <span className="flex flex-wrap gap-1.5">
                        {tags.map(tag => <Badge key={tag}>{tag}</Badge>)}
                    </span>
                )}
            </button>
        </li>
    );
}
