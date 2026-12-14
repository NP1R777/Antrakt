import {
    Avatar, Box, Button, Flex, Grid, Link, Menu, MenuButton, MenuItem, MenuList, Text, Tooltip,
} from '@chakra-ui/react';
import { AddIcon, UnlockIcon } from '@chakra-ui/icons';
import { NavLink, Link as RouterLink, useNavigate } from 'react-router-dom';
import { useAuth } from '../contexts/AuthContext';
import { useSiteContent } from '../contexts/SiteContentContext';

interface DesktopNavigationProps {
    items: { label: string; href: string }[];
    onLogin: () => void;
    onRegister: () => void;
    onLogout: () => Promise<void>;
}

const focusStyle = { outline: '2px solid #F4D34F', outlineOffset: '4px' };
const quietButton = {
    size: 'sm' as const,
    h: '44px',
    px: { md: 2, xl: 3 },
    borderRadius: '9px',
    fontSize: '15px',
    fontWeight: 500,
    textTransform: 'none' as const,
    letterSpacing: 'normal',
    _focusVisible: focusStyle,
};

export default function DesktopNavigation({ items, onLogin, onRegister, onLogout }: DesktopNavigationProps) {
    const { user, isAuthenticated } = useAuth();
    const { getText } = useSiteContent();
    const navigate = useNavigate();

    return (
        <Grid
            display={{ base: 'none', md: 'grid' }}
            maxW="1600px" mx="auto" px={{ md: 4, xl: 6 }} py={4}
            templateColumns="minmax(0, 1fr) auto minmax(0, 1fr)"
            alignItems="center" columnGap={{ md: 3, xl: 4 }}
        >
            <Link as={RouterLink} to="/" color="white" borderRadius="sm" justifySelf="start" minW={0}
                _hover={{ textDecoration: 'none' }} _focusVisible={focusStyle}>
                <Text fontSize={{ md: '32px', xl: '36px' }} lineHeight="1" fontWeight={800} letterSpacing="0.08em">
                    {getText('nav.logo', 'ННТ')}
                </Text>
                <Text display={{ md: 'none', xl: 'block' }} mt="7px" fontSize="10px" lineHeight="1.3"
                    letterSpacing="0.16em" textTransform="uppercase" color="whiteAlpha.700">
                    {getText('nav.brand_full', 'Норильский народный театр')}
                </Text>
            </Link>

            <Flex gridColumn={2} align="center"
                maxW={{ md: 'calc(100vw - 432px)', xl: 'calc(100vw - 720px)' }}
                gap={{ md: 1, '2xl': 2 }} flexWrap="nowrap" minW={0}
                overflowX="auto" aria-label="Разделы сайта"
                sx={{ scrollbarWidth: 'thin', scrollbarColor: '#555 transparent' }}>
                {items.filter(item => item.href !== 'afisha').map(item => (
                    <Link key={item.href} as={NavLink} to={`/${item.href}`}
                        position="relative" px={{ md: 2, '2xl': 3 }} py="12px" flexShrink={0}
                        borderRadius="10px" color="whiteAlpha.800"
                        fontSize={{ md: '16px', '2xl': '18px' }} lineHeight="20px"
                        fontWeight={500} whiteSpace="nowrap"
                        transition="background-color 160ms ease, color 160ms ease"
                        _hover={{ textDecoration: 'none', bg: 'whiteAlpha.100', color: 'white' }}
                        _focusVisible={focusStyle}
                        _activeLink={{
                            color: 'white', bg: 'whiteAlpha.100',
                            _after: {
                                content: '""', position: 'absolute', h: '2px',
                                bottom: '3px', left: '12px', right: '12px',
                                bg: 'whiteAlpha.900', borderRadius: 'full',
                            },
                        }}>
                        {item.label}
                    </Link>
                ))}
            </Flex>

            <Flex gridColumn={3} align="center" justify="flex-end"
                gap={{ md: 1, xl: 2 }} flexWrap="nowrap" minW={0}>
                <Button {...quietButton} as={RouterLink} to="/afisha"
                    aria-label="Смотреть афишу" bg="#F4D34F" color="#14120A"
                    px={{ md: 3, xl: 4 }} fontWeight={600} flexShrink={0}
                    rightIcon={<svg aria-hidden="true" focusable="false" width="16" height="16" viewBox="0 0 24 24"
                        fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round">
                        <path d="M7 17 17 7M7 7h10v10" />
                    </svg>}
                    _hover={{ bg: '#FFE477' }} _active={{ bg: '#E5C23C' }}>
                    <Box as="span" display={{ md: 'none', xl: 'inline' }}>Смотреть афишу</Box>
                    <Box as="span" display={{ md: 'inline', xl: 'none' }}>Афиша</Box>
                </Button>
                {!isAuthenticated ? (
                    <>
                        <Tooltip label="Войти" hasArrow>
                            <Button {...quietButton} variant="ghost" color="whiteAlpha.900"
                                aria-label="Войти" flexShrink={0} minW={{ md: '36px', '2xl': 'auto' }}
                                _hover={{ bg: 'whiteAlpha.100', color: 'white' }} onClick={onLogin}>
                                <Box as="span" display={{ md: 'none', '2xl': 'inline' }}>Войти</Box>
                                <UnlockIcon display={{ md: 'inline', '2xl': 'none' }} aria-hidden="true" />
                            </Button>
                        </Tooltip>
                        <Tooltip label="Регистрация" hasArrow>
                            <Button {...quietButton} variant="outline" color="whiteAlpha.900"
                                aria-label="Регистрация" flexShrink={0} minW={{ md: '36px', '2xl': 'auto' }}
                                borderColor="whiteAlpha.400" bg="transparent"
                                _hover={{ bg: 'whiteAlpha.100', borderColor: 'whiteAlpha.700' }}
                                onClick={onRegister}>
                                <Box as="span" display={{ md: 'none', '2xl': 'inline' }}>Регистрация</Box>
                                <AddIcon display={{ md: 'inline', '2xl': 'none' }} aria-hidden="true" />
                            </Button>
                        </Tooltip>
                    </>
                ) : user?.is_superuser ? (
                    <Button {...quietButton} variant="outline" color="whiteAlpha.900"
                        borderColor="whiteAlpha.400" _hover={{ bg: 'whiteAlpha.100' }}
                        aria-label="Админ-панель" flexShrink={0} onClick={() => navigate('/admin')}>
                        <Box as="span" display={{ md: 'none', '2xl': 'inline' }}>Админ-панель</Box>
                        <Box as="span" display={{ md: 'inline', '2xl': 'none' }}>Админ</Box>
                    </Button>
                ) : (
                    <Menu>
                        <MenuButton as={Button} {...quietButton} variant="ghost" px={1}
                            aria-label="Меню профиля" _hover={{ bg: 'whiteAlpha.100' }}>
                            <Avatar size="sm" name={user?.email || 'User'}
                                src={user?.profile_photo || undefined} bg="#f2f2f2" color="#0a0a0a" />
                        </MenuButton>
                        <MenuList bg="#111111" borderColor="whiteAlpha.200" borderRadius="xl" p={1}>
                            <MenuItem bg="transparent" color="white" borderRadius="lg"
                                _focus={{ bg: 'whiteAlpha.100' }} _hover={{ bg: 'whiteAlpha.100' }}
                                onClick={() => navigate(`/profile/${user?.id}`)}>
                                Профиль
                            </MenuItem>
                            <MenuItem bg="transparent" color="white" borderRadius="lg"
                                _focus={{ bg: 'whiteAlpha.100' }} _hover={{ bg: 'whiteAlpha.100' }}
                                onClick={onLogout}>
                                Выйти
                            </MenuItem>
                        </MenuList>
                    </Menu>
                )}
            </Flex>
        </Grid>
    );
}
