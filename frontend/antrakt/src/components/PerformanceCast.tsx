import { useState } from 'react';
import { formatShowDate } from '../utils/showDate';
import {
    Box, Button, Flex, Modal, ModalBody, ModalCloseButton, ModalContent,
    ModalFooter, ModalHeader, ModalOverlay, Select, Text, VStack, useDisclosure,
} from '@chakra-ui/react';
import { ArrowForwardIcon } from '@chakra-ui/icons';
import { Link as RouterLink } from 'react-router-dom';

export interface CastMember {
    id?: number;
    actor?: number | null;
    director?: number | null;
    actor_name?: string;
    role: string;
    show_id?: number | null;
    show_datetime?: string | null;
}

interface PerformanceCastProps {
    title: string;
    cast: CastMember[];
    history?: CastMember[];
}

/** Group people, not role assignments; filtering by show happens before grouping. */
export function groupCastMembers(rows: CastMember[]) {
    const result = new Map<string, { member: CastMember; dates: string[]; undated: boolean;
        rolesByDate: Record<string, string[]>; undatedRoles: string[] }>();
    const normalize = (value: string) => value.normalize('NFKC').trim().replace(/\s+/g, ' ').toLocaleLowerCase('ru');
    const splitRoles = (role: string) => (role || '').split('/').map(value => value.trim()).filter(Boolean);
    for (const member of rows) {
        const key = JSON.stringify(member.actor ? ['actor', member.actor] : member.director
            ? ['director', member.director] : ['guest', normalize(member.actor_name || '')]);
        const item = result.get(key) || { member: { ...member, role: '' }, dates: [], undated: false,
            rolesByDate: {}, undatedRoles: [] };
        const roles = splitRoles(member.role);
        item.member.role = Array.from(new Set([...splitRoles(item.member.role), ...roles])).join(' / ');
        if (member.show_datetime) {
            if (!item.dates.includes(member.show_datetime)) item.dates.push(member.show_datetime);
            item.rolesByDate[member.show_datetime] = Array.from(new Set([
                ...item.rolesByDate[member.show_datetime] || [], ...roles,
            ]));
        } else {
            item.undated = true;
            item.undatedRoles = Array.from(new Set([...item.undatedRoles, ...roles]));
        }
        result.set(key, item);
    }
    return result;
}

export default function PerformanceCast({ title, cast, history }: PerformanceCastProps) {
    const { isOpen, onOpen, onClose } = useDisclosure();

    const [selectedShow, setSelectedShow] = useState('all');
    const entries = history ?? cast;
    const dates = Array.from(new Set(entries.map(member => member.show_datetime).filter((value): value is string => Boolean(value)))).sort();
    const visible = entries.filter(member => selectedShow === 'all' ||
        (selectedShow === 'undated' ? !member.show_datetime : member.show_datetime === selectedShow));
    const grouped = groupCastMembers(visible);
    const count = groupCastMembers(entries).size;
    if (count === 0) return null;

    return (
        <Box w="full">
            <Text fontSize="md" color="#e0e0e0" mb={2} fontWeight="bold">
                Актёрский состав:
            </Text>
            <Button onClick={() => { setSelectedShow('all'); onOpen(); }} variant="outline" color="#F4D34F"
                borderColor="rgba(244, 211, 79, 0.6)" borderRadius="lg"
                whiteSpace="normal" h="auto" minH="44px" py={3}
                textTransform="none" letterSpacing="normal" fontWeight={600}
                fontSize="md" maxW="full" rightIcon={<ArrowForwardIcon />}
                _hover={{ bg: 'rgba(244, 211, 79, 0.08)', borderColor: '#F4D34F' }}
                _focusVisible={{ outline: '2px solid #F4D34F', outlineOffset: '4px' }}>
                Актёры и роли · {count}
            </Button>

            <Modal isOpen={isOpen} onClose={onClose} isCentered scrollBehavior="inside" size="xl">
                <ModalOverlay bg="blackAlpha.800" backdropFilter="blur(4px)" />
                <ModalContent bg="#151515" color="white" borderRadius="2xl"
                    border="1px solid" borderColor="whiteAlpha.300"
                    mx={3} my={4} maxH={{ base: 'calc(100dvh - 32px)', md: 'min(80dvh, 760px)' }}>
                    <ModalHeader px={{ base: 4, md: 6 }} pt={6} pb={4} pr={12}>
                        <Text as="h2" fontSize={{ base: 'xl', md: '2xl' }} fontWeight="bold">
                            Актёрский состав
                        </Text>
                        <Text mt={1} fontSize="sm" fontWeight="normal" color="gray.400"
                            overflowWrap="anywhere">
                            {title} · Записей: {count}
                        </Text>
                    </ModalHeader>
                    <ModalCloseButton aria-label="Закрыть состав" top={4} right={3}
                        _hover={{ bg: 'whiteAlpha.100' }} />
                    <Box px={{ base: 4, md: 6 }} pb={4}>
                        <Select aria-label="Показ спектакля" value={selectedShow}
                            onChange={event => setSelectedShow(event.target.value)} bg="#222" borderColor="whiteAlpha.300">
                            <option value="all">Все показы</option>
                            {dates.map(date => <option key={date} value={date}>{formatShowDate(date)}</option>)}
                            {entries.some(member => !member.show_datetime) && <option value="undated">Дата показа не указана</option>}
                        </Select>
                    </Box>
                    <ModalBody px={{ base: 4, md: 6 }} pb={2}
                        sx={{ scrollbarWidth: 'thin', scrollbarColor: '#555 transparent' }}>
                        <VStack as="ul" listStyleType="none" m={0} p={0} align="stretch" spacing={3}>
                            {Array.from(grouped.entries()).map(([key, { member, dates: memberDates, undated, rolesByDate, undatedRoles }]) => {
                                const name = member.actor_name?.trim() || 'Актёр';
                                const profilePath = member.actor
                                    ? `/actor/${member.actor}`
                                    : member.director ? `/director/${member.director}` : null;
                                const profileLabel = member.actor ? 'Об актёре' : 'О режиссёре';

                                return (
                                    <Flex as="li" key={key}
                                        direction={{ base: 'column', sm: 'row' }}
                                        align={{ base: 'stretch', sm: 'center' }}
                                        justify="space-between" gap={{ base: 1, sm: 4 }}
                                        p={4} bg="whiteAlpha.50" border="1px solid"
                                        borderColor="whiteAlpha.200" borderRadius="xl">
                                        <Box minW={0} overflowWrap="anywhere">
                                            <Text fontWeight={600}>{name}</Text>
                                            <Text mt={1} color="gray.400" fontSize="sm" whiteSpace="pre-line">
                                                {member.role?.trim() || 'Роль не указана'}
                                            </Text>
                                            {memberDates.map(date => <Text key={date} mt={1} color="gray.400" fontSize="xs">
                                                {formatShowDate(date)} — {rolesByDate[date].join(' / ') || 'Роль не указана'}
                                            </Text>)}
                                            {undated && <Text mt={1} color="gray.400" fontSize="xs">Дата показа не указана — {undatedRoles.join(' / ') || 'Роль не указана'}</Text>}
                                        </Box>
                                        {profilePath && (
                                            <Button as={RouterLink} to={profilePath} onClick={onClose}
                                                aria-label={`${profileLabel}: ${name}`}
                                                variant="link" color="#F4D34F" fontSize="sm"
                                                fontWeight={500} textTransform="none" letterSpacing="normal"
                                                rightIcon={<ArrowForwardIcon />} flexShrink={0}
                                                minH="44px" alignSelf={{ base: 'flex-start', sm: 'center' }}
                                                _hover={{ color: '#FFE477', textDecoration: 'underline' }}>
                                                {profileLabel}
                                            </Button>
                                        )}
                                    </Flex>
                                );
                            })}
                        </VStack>
                    </ModalBody>
                    <ModalFooter px={{ base: 4, md: 6 }} py={4} borderTop="1px solid"
                        borderColor="whiteAlpha.100" justifyContent="center">
                        <Button onClick={onClose} variant="outline" borderColor="whiteAlpha.400"
                            color="white" minH="44px"
                            textTransform="none" letterSpacing="normal" fontWeight={500}
                            minW="140px" _hover={{ bg: 'whiteAlpha.100' }}>
                            Закрыть
                        </Button>
                    </ModalFooter>
                </ModalContent>
            </Modal>
        </Box>
    );
}
