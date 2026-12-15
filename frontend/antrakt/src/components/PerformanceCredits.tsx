import React from 'react';
import { formatShowDate } from '../utils/showDate';
import { Box, BoxProps, Heading, SimpleGrid, Text } from '@chakra-ui/react';
import { Link } from 'react-router-dom';

export interface PerformanceCredit {
    performance_id: number | null;
    title: string | null;
    role?: string | null;
    year?: number | null;
    team?: string | null;
    legacy: boolean;
    years?: number[];
    teams?: string[];
    shows?: { show_id: number | null; show_datetime: string; role: string }[];
    undated_roles?: string[];
}

export interface CreditPerformance {
    id: number;
    title: string;
    deleted_at?: string | null;
}

/** Navigation fallback only: never infer dates or persist a title-based relationship. */
export function creditPerformanceId(credit: PerformanceCredit, performances: CreditPerformance[]): number | null {
    if (Number.isSafeInteger(credit.performance_id) && (credit.performance_id || 0) > 0) return credit.performance_id;
    const normalize = (title: string) => title.normalize('NFKC').trim().replace(/\s+/g, ' ').toLocaleLowerCase('ru');
    const title = normalize(credit.title || '');
    if (!title) return null;
    const ids = new Set(performances.filter(item => !item.deleted_at && normalize(item.title) === title)
        .map(item => item.id).filter(id => Number.isSafeInteger(id) && id > 0));
    return ids.size === 1 ? Array.from(ids)[0] : null;
}

function CreditCard({ to, ...props }: BoxProps & { to?: string }) {
    return to ? <Box as={Link} to={to} {...props} /> : <Box as="article" {...props} />;
}

/** Presentation grouping only: preserve every role/date and group the same production title across record IDs. */
export function groupPerformanceCredits(credits: PerformanceCredit[] = [], performances: CreditPerformance[] = []): PerformanceCredit[] {
    const known = [...performances, ...credits.filter(credit => credit.performance_id && credit.title)
        .map(credit => ({ id: credit.performance_id!, title: credit.title! }))];
    const groups = new Map<string, PerformanceCredit>();
    const normalize = (value: string) => value.normalize('NFKC').trim().replace(/\s+/g, ' ').toLocaleLowerCase('ru');
    const parts = (role?: string | null) => (role || '').split('/').map(value => value.trim()).filter(Boolean);
    const titlesById = new Map(known.map(item => [item.id, item.title]));
    const groupIds = new Map<string, Set<number>>();
    for (const [index, credit] of Array.from(credits.entries())) {
        const id = creditPerformanceId(credit, known);
        const title = (id ? titlesById.get(id) : null) || credit.title || '';
        const key = normalize(title) || `untitled:${id ?? index}`;
        const ids = groupIds.get(key) || new Set<number>();
        if (id) ids.add(id);
        groupIds.set(key, ids);
        const item = groups.get(key) || { ...credit, performance_id: id, role: '', shows: [], undated_roles: [], years: [], teams: [] };
        item.title = title || null;
        // One displayed production, but never guess between multiple navigation targets.
        item.performance_id = ids.size === 1 ? Array.from(ids)[0] : null;
        item.role = Array.from(new Set([...parts(item.role), ...parts(credit.role),
            ...(credit.shows || []).flatMap(show => parts(show.role)), ...(credit.undated_roles || []).flatMap(parts)])).join(' / ');
        for (const show of credit.shows || []) {
            const same = (existing: NonNullable<PerformanceCredit['shows']>[number]) =>
                existing.show_id === show.show_id && new Date(existing.show_datetime).getTime() === new Date(show.show_datetime).getTime() && existing.role === show.role;
            if (!item.shows!.some(same)) item.shows!.push({ ...show });
        }
        item.undated_roles = Array.from(new Set([...item.undated_roles!, ...credit.undated_roles || [],
            ...(!credit.shows?.length ? parts(credit.role) : [])]));
        item.years = Array.from(new Set([...item.years!, ...credit.years || [], ...(credit.year != null ? [credit.year] : [])]));
        item.teams = Array.from(new Set([...item.teams!, ...credit.teams || [], ...(credit.team ? [credit.team] : [])]));
        groups.set(key, item);
    }
    return Array.from(groups.values());
}

export default function PerformanceCredits({ credits, performances = [] }: {
    credits?: PerformanceCredit[];
    performances?: CreditPerformance[];
}) {
    const grouped = groupPerformanceCredits(credits, performances);
    if (!grouped.length) return null;
    return <Box w="full" minW={0} mt={6} color="white">
        <Heading as="h3" size="sm" mb={3}>Спектакли</Heading>
        <SimpleGrid columns={{ base: 1, sm: 2 }} spacing={2} alignItems="stretch" autoRows="1fr">
            {grouped.map((credit, index) => {
                const id = credit.performance_id;
                const title = credit.title || 'Без названия';
                return <CreditCard key={`${id}-${index}`} to={id ? `/performance/${id}` : undefined}
                    aria-label={id ? `Открыть спектакль «${title}»` : undefined}
                    display="block" h="full" p={3} minW={0} border="1px solid" borderColor="whiteAlpha.100"
                    borderRadius="lg" bg="whiteAlpha.50" overflowWrap="anywhere"
                    transition="background-color 160ms ease, border-color 160ms ease, box-shadow 160ms ease"
                    sx={{ '@media (prefers-reduced-motion: reduce)': { transition: 'none' } }}
                    _hover={id ? { textDecoration: 'none', bg: 'rgba(244,211,79,0.06)',
                        borderColor: 'rgba(244,211,79,0.5)', boxShadow: '0 0 14px rgba(244,211,79,0.08)' } : undefined}
                    _focusVisible={{ outline: '2px solid #F4D34F', outlineOffset: '3px' }}>
                    <Heading as="h4" fontFamily="body" fontSize="md" fontWeight={600} lineHeight="1.4">{title}</Heading>
                    {credit.role && <Text color="#E5CE76" fontSize="sm" mt={1}>{credit.role}</Text>}
                    {credit.shows?.length ? <Box mt={1}>
                        {credit.shows.map((show, i) => <Text key={`${show.show_id}-${show.role}-${i}`} color="gray.400" fontSize="xs" mt={1}>
                            {show.role || 'Роль не указана'} — {formatShowDate(show.show_datetime)}
                        </Text>)}
                        {credit.undated_roles?.map(role => <Text key={role} color="gray.500" fontSize="xs" mt={1}>
                            {role || 'Роль не указана'} — Дата показа не указана
                        </Text>)}
                    </Box> : credit.role && <Text color="gray.500" fontSize="xs" mt={1}>Дата показа не указана</Text>}
                    {credit.years?.map(year => <Text key={year} color="gray.400" fontSize="xs" mt={1}>Год: {year}</Text>)}
                    {credit.teams?.map(team => <Text key={team} color="gray.400" fontSize="xs" mt={1}>Коллектив: {team}</Text>)}
                </CreditCard>;
            })}
        </SimpleGrid>
    </Box>;
}
