import type { Metadata } from 'next';
import { QueryProvider } from '../components/providers/QueryProvider';
import { AuthProvider } from '../hooks/useAuth';
import { MessageStackProvider } from '../hooks/useMessageStack';
import { SiteChrome } from '../components/layout/SiteChrome';
import { fetchTowns } from '../services/eventService';
import './globals.css';

// Paste the code from Google Search Console between the quotes: the content="..."
// part of the tag Google shows, not the whole tag. Steps: docs/seo-ops-playbook.md.
const GOOGLE_VERIFICATION_CODE = '';

export const metadata: Metadata = {
  metadataBase: new URL('https://thecommons.town'),
  title: 'The Commons - Community Events',
  description:
    'Find local events in your town. The Commons connects neighbors and supports local community.',
  verification: { google: GOOGLE_VERIFICATION_CODE || undefined },
};

export default async function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  // Refreshed hourly, so pages built while the API was unreachable gain their links.
  const towns = await fetchTowns({ next: { revalidate: 3600 } }).catch(() => []);

  return (
    <html lang="en">
      <body>
        <QueryProvider>
          <AuthProvider>
            <MessageStackProvider>
              <SiteChrome towns={towns}>{children}</SiteChrome>
            </MessageStackProvider>
          </AuthProvider>
        </QueryProvider>
      </body>
    </html>
  );
}
