import {
    Avatar, Button, Flex, Grid, Link, Menu, MenuButton, MenuItem, MenuList, Text,
} from '@chakra-ui/react';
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
    h: '38px',
    borderRadius: '9px',
    fontSize: '13px',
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
            maxW="1600px" mx="auto" px={{ md: 6, xl: 8 }} py={4}
            templateColumns={{ md: 'auto minmax(0, 1fr)', xl: 'auto minmax(0, 1fr) auto' }}
            alignItems="center" columnGap={{ md: 5, xl: 4, '2xl': 8 }} rowGap={3}
        >
            <Link as={RouterLink} to="/" color="white" borderRadius="sm"
                _hover={{ textDecoration: 'none' }} _focusVisible={focusStyle}>
                <Text fontSize="32px" lineHeight="1" fontWeight={800} letterSpacing="0.08em">
                    {getText('nav.logo', 'ННТ')}
                </Text>
                <Text mt="7px" fontSize={{ md: '8px', '2xl': '9px' }} lineHeight="1.3"
                    letterSpacing="0.16em" textTransform="uppercase" color="whiteAlpha.700">
                    {getText('nav.brand_full', 'Норильский народный театр')}
                </Text>
            </Link>

            <Flex gridArea={{ md: '2 / 1 / 3 / -1', xl: '1 / 2 / 2 / 3' }}
                align="center" justify="center"
                gap={{ md: 1, '2xl': 2 }} flexWrap="wrap" minW={0}>
                {items.filter(item => item.href !== 'afisha').map(item => (
                    <Link key={item.href} as={NavLink} to={`/${item.href}`}
                        position="relative" px={{ md: 2, '2xl': 3 }} py="10px"
                        borderRadius="10px" color="whiteAlpha.800"
                        fontSize={{ md: '13px', xl: '14px' }} lineHeight="20px"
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

            <Flex gridArea={{ md: '1 / 2 / 2 / 3', xl: '1 / 3 / 2 / 4' }}
                align="center" justify="flex-end" gap={{ md: 2, '2xl': 3 }} flexWrap="wrap">
                <Button {...quietButton} as={RouterLink} to="/afisha"
                    bg="#F4D34F" color="#14120A" px={4} fontWeight={600}
                    rightIcon={<svg aria-hidden="true" focusable="false" width="16" height="16" viewBox="0 0 24 24"
                        fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round">
                        <path d="M7 17 17 7M7 7h10v10" />
                    </svg>}
                    _hover={{ bg: '#FFE477' }} _active={{ bg: '#E5C23C' }}>
                    Смотреть афишу
                </Button>
                {!isAuthenticated ? (
                    <>
                        <Button {...quietButton} variant="ghost" color="whiteAlpha.900"
                            _hover={{ bg: 'whiteAlpha.100', color: 'white' }} onClick={onLogin}>
                            Войти
                        </Button>
                        <Button {...quietButton} variant="outline" color="whiteAlpha.900"
                            borderColor="whiteAlpha.400" bg="transparent"
                            _hover={{ bg: 'whiteAlpha.100', borderColor: 'whiteAlpha.700' }}
                            onClick={onRegister}>
                            Регистрация
                        </Button>
                    </>
                ) : user?.is_superuser ? (
                    <Button {...quietButton} variant="outline" color="whiteAlpha.900"
                        borderColor="whiteAlpha.400" _hover={{ bg: 'whiteAlpha.100' }}
                        onClick={() => navigate('/admin')}>
                        Админ-панель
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
