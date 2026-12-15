import React from 'react';
import { formatShowDate } from '../utils/showDate';
import { Box, BoxProps, Flex, Heading, SimpleGrid, Text, usePrefersReducedMotion } from '@chakra-ui/react';
import { Link } from 'react-router-dom';

export interface PerformanceCredit {
    performance_id: number | null;
    title: string | null;
    role?: string | null;
    year?: number | null;
    team?: string | null;
    legacy: boolean;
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

function ArrowMark() {
    return <svg aria-hidden="true" focusable="false" width="19" height="19" viewBox="0 0 24 24"
        fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round">
        <path d="M7 17 17 7M7 7h10v10" />
    </svg>;
}

export default function PerformanceCredits({ credits, performances = [] }: {
    credits?: PerformanceCredit[];
    performances?: CreditPerformance[];
}) {
    const reducedMotion = usePrefersReducedMotion();
    if (!credits?.length) return null;
    return <Box w="full" mt={8} color="white">
        <Heading as="h3" size="sm" mb={4}>Спектакли</Heading>
        <SimpleGrid columns={{ base: 1, sm: 2 }} spacing={4}>
            {credits.map((credit, index) => {
                const id = creditPerformanceId(credit, performances);
                const title = credit.title || 'Без названия';
                const showCount = new Set(credit.shows?.map(show => show.show_id ?? show.show_datetime)).size;
                return <CreditCard key={`${credit.performance_id}-${index}`}
                    to={id ? `/performance/${id}` : undefined} data-group="true"
                    aria-label={id ? `Открыть спектакль «${title}»` : undefined}
                    display="flex" flexDirection="column" position="relative" overflow="hidden"
                    p={{ base: 5, md: 6 }} minW={0} minH="210px" border="1px solid"
                    borderColor="whiteAlpha.200" borderRadius="2xl"
                    bg="linear-gradient(140deg, #1d1d21 0%, #111114 80%)"
                    boxShadow="0 8px 24px rgba(0,0,0,0.12)"
                    transition={reducedMotion ? 'none' : 'transform 180ms ease, border-color 180ms ease, box-shadow 180ms ease'}
                    _before={{ content: '""', position: 'absolute', top: 6, bottom: 6, left: 0,
                        width: '3px', borderRadius: 'full', bg: 'linear-gradient(#F4D34F, rgba(244,211,79,0.08))' }}
                    _after={{ content: '""', position: 'absolute', top: '-60px', right: '-60px',
                        width: '180px', height: '180px', pointerEvents: 'none',
                        bg: 'radial-gradient(circle, rgba(244,211,79,0.09), transparent 70%)' }}
                    _hover={id ? { textDecoration: 'none', borderColor: 'rgba(244,211,79,0.65)',
                        transform: reducedMotion ? 'none' : 'translateY(-4px)',
                        boxShadow: '0 12px 32px rgba(0,0,0,0.3), 0 0 24px rgba(244,211,79,0.1)' } : undefined}
                    _focusVisible={{ outline: '2px solid #F4D34F', outlineOffset: '4px', borderColor: '#F4D34F' }}>
                    <Flex position="relative" zIndex={1} align="center" justify="space-between" gap={3} mb={4}>
                        <Text fontSize="10px" fontWeight={600} letterSpacing="0.16em" textTransform="uppercase" color="gray.400">
                            История участия
                        </Text>
                        {id && <Flex aria-hidden="true" align="center" justify="center" boxSize="32px"
                            flexShrink={0} border="1px solid" borderColor="whiteAlpha.200" borderRadius="full" color="gray.400"
                            _groupHover={{ bg: 'rgba(244,211,79,0.12)', color: '#F4D34F', borderColor: 'rgba(244,211,79,0.4)' }}>
                            <ArrowMark />
                        </Flex>}
                    </Flex>
                    <Box position="relative" zIndex={1} flex={1} minW={0} overflowWrap="anywhere">
                        <Heading as="h4" fontFamily="body" fontSize={{ base: 'lg', md: 'xl' }} lineHeight="1.35" fontWeight={600} mb={3}>
                            {title}
                        </Heading>
                        {credit.role && <Text color="#F4D34F" fontSize="sm" lineHeight="1.6" mb={3}>{credit.role}</Text>}
                        {credit.shows?.length ? <Box borderTop="1px solid" borderColor="whiteAlpha.100" pt={3} mt={3}>
                            <Text fontSize="xs" color="gray.500" mb={2}>Показов: {showCount}</Text>
                            {credit.shows.map((show, i) => <Text key={`${show.show_id}-${show.role}-${i}`} color="gray.400" fontSize="sm" mt={1}>
                                {show.role || 'Роль не указана'} — {formatShowDate(show.show_datetime)}
                            </Text>)}
                            {credit.undated_roles?.map(role => <Text key={role} color="gray.400" fontSize="sm" mt={1}>
                                {role || 'Роль не указана'} — Дата показа не указана
                            </Text>)}
                        </Box> : credit.role && <Text color="gray.500" fontSize="xs">Дата показа не указана</Text>}
                        {credit.year != null && <Text color="gray.400" fontSize="sm" mt={2}>Год: {credit.year}</Text>}
                        {credit.team && <Text color="gray.400" fontSize="sm" mt={1}>Коллектив: {credit.team}</Text>}
                    </Box>
                    <Text position="relative" zIndex={1} mt={5} pt={3} borderTop="1px solid" borderColor="whiteAlpha.100"
                        fontSize="xs" fontWeight={500} color={id ? '#F4D34F' : 'gray.500'}>
                        {id ? 'Открыть спектакль' : 'Историческая запись'}
                    </Text>
                </CreditCard>;
            })}
        </SimpleGrid>
    </Box>;
}
