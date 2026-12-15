import Image from "../../components/ContentImage";
import PerformanceCredits, { PerformanceCredit } from '../../components/PerformanceCredits';
import React, { useState, useEffect } from "react";
import { useParams, useNavigate } from "react-router-dom";
import axios from "axios";
import {
    Box,
    VStack,
    Heading,
    Text,
    Grid,
    GridItem,
    Flex,
    Button,
    chakra,
    Spinner,
    Modal,
    ModalOverlay,
    ModalContent,
    ModalHeader,
    ModalFooter,
    ModalBody,
    ModalCloseButton,
    useDisclosure
} from "@chakra-ui/react";
import { motion } from "framer-motion";
import Footer from "../../components/Footer";
import ReviewsSection from "../../components/ReviewsSection";
import Navigation from "../../components/Navigation";
import PageFetchError from "../../components/PageFetchError";
import { ChevronLeftIcon } from "@chakra-ui/icons";
import { FaTheaterMasks, FaFilm, FaQuoteLeft, FaUserTie, FaBook, FaUser, FaPaintBrush, FaVideo, FaMusic } from "react-icons/fa";
import { API_URL } from '../../config'
import { getImageUrl } from '../../utils/imageUrl';
import { truncateMeta, usePageMeta } from '../../hooks/usePageMeta';


// Стилизованные компоненты для иконок
const CFaTheaterMasks = chakra(FaTheaterMasks as any);
const CFaFilm = chakra(FaFilm as any);
const CFaQuoteLeft = chakra(FaQuoteLeft as any);
const CFaUserTie = chakra(FaUserTie as any);
const CFaBook = chakra(FaBook as any);
const CFaUser = chakra(FaUser as any);
const CFaPaintBrush = chakra(FaPaintBrush as any);
const CFaVideo = chakra(FaVideo as any);
const CFaMusic = chakra(FaMusic as any);

const MotionBox = motion(Box);

// Интерфейс для данных режиссёра
interface ServerDirector {
    performance_credits?: PerformanceCredit[];
    name: string;
    image_url: string;
    description: string;
    perfomances: string[] | null;
    years: number[] | null;
    team_name: string[] | null;
    team_section?: 'artistic_director' | 'director';
}

// Интерфейс для спектакля
interface Performance {
    id: number;
    title: string;
    author: string;
    genre: string;
    age_limit: string;
    duration: string | null;
    premiere_date: string | null;
    production_team: string[] | null;
    description: string;
    afisha: boolean;
    image_url: string;
    images_list: string[] | null;
}

const DirectorDetail: React.FC = () => {
    const { id } = useParams<{ id: string }>();
    const navigate = useNavigate();
    const [director, setDirector] = useState<ServerDirector | null>(null);
    const [performances, setPerformances] = useState<Performance[]>([]);
    const [loading, setLoading] = useState(true);
    const [error, setError] = useState("");
    const [notFoundPerformance, setNotFoundPerformance] = useState<string>("");
    const { isOpen, onOpen, onClose } = useDisclosure();

    const sectionRole =
        director?.team_section === 'artistic_director'
            ? 'Художественный руководитель'
            : 'Режиссёр';

    usePageMeta(
        director?.name,
        director
            ? truncateMeta(
                director.description ||
                `${sectionRole} Норильского народного театра${director.name ? ` — ${director.name}` : ''}.`
              )
            : null
    );

    // Функция для извлечения названия из кавычек
    const extractTitleFromQuotes = (fullTitle: string): string => {
        // Ищем текст в кавычках: "название"
        const quotesMatch = fullTitle.match(/["«»"](.*?)["«»"]/);
        if (quotesMatch && quotesMatch[1]) {
            return quotesMatch[1].trim();
        }
        // Если кавычек нет, возвращаем исходное название
        return fullTitle.trim();
    };

    // Функция для поиска точного совпадения спектакля
    const findExactPerformance = (searchTitle: string): Performance | null => {
        const cleanSearchTitle = searchTitle.toLowerCase().trim();
        return performances.find(performance =>
            performance.title.toLowerCase().trim() === cleanSearchTitle
        ) || null;
    };

    // Функция для обработки клика по карточке спектакля
    const handlePerformanceClick = (performanceTitle: string) => {
        // Извлекаем название из кавычек
        const titleFromQuotes = extractTitleFromQuotes(performanceTitle);

        console.log(`Исходное название: "${performanceTitle}"`);
        console.log(`Название из кавычек: "${titleFromQuotes}"`);

        // Ищем точное совпадение только по названию из кавычек
        const performance = findExactPerformance(titleFromQuotes);

        if (performance) {
            console.log(`Найдено точное совпадение: "${titleFromQuotes}" -> "${performance.title}"`);
            navigate(`/performance/${performance.id}`);
        } else {
            console.log(`Спектакль не найден: "${titleFromQuotes}"`);
            setNotFoundPerformance(titleFromQuotes);
            onOpen();
        }
    };

    useEffect(() => {
        const fetchData = async () => {
            try {
                setLoading(true);

                // Загружаем данные режиссёра и список всех спектаклей параллельно
                const [directorResponse, performancesResponse] = await Promise.all([
                    axios.get(`${API_URL}/director${id}`),
                    axios.get(`${API_URL}/perfomances/`)
                ]);

                setDirector({
                    ...directorResponse.data,
                    perfomances: directorResponse.data.perfomances || [],
                    years: directorResponse.data.years || [],
                    team_name: directorResponse.data.team_name || []
                });

                setPerformances(performancesResponse.data);
            } catch (err) {
                setError("Ошибка загрузки данных режиссёра");
                console.error(err);
            } finally {
                setLoading(false);
            }
        };

        if (id) {
            fetchData();
        }
    }, [id]);

    if (loading) {
        return (
            <Flex justify="center" align="center" minH="100vh" bg="black">
                <Spinner size="xl" color="#d9d9d9" />
            </Flex>
        );
    }

    if (error) {
        return (
            <Box minH="100vh" bg="black">
                <Navigation />
                <Box py={{ base: 12, md: 20 }} px={4}>
                    <PageFetchError message={error} />
                </Box>
                <Footer />
            </Box>
        );
    }

    if (!director) {
        return (
            <Box textAlign="center" py={{ base: 12, md: 20 }} bg="black">
                <Heading size="md" mb={4} color="white">Режиссёр не найден</Heading>
                <Button
                    variant="outline"
                    color="#e2e2e2"
                    _hover={{ color: "#efefef", borderColor: "#efefef" }}
                    size="sm"
                    fontSize="sm"
                    onClick={() => navigate("/team")}
                >
                    Вернуться к команде
                </Button>
            </Box>
        );
    }

    return (
        <Box bg="black" display="flex" flexDirection="column" minH="100vh">
            <Navigation />
            <Box flex="1" py={{ base: 12, md: 20 }} px={{ base: 4, md: 8 }} bg="black" position="relative">
                {/* Декоративный элемент */}
                <MotionBox
                    position="absolute"
                    bottom="-20%"
                    left="-10%"
                    w="500px"
                    h="500px"
                    bg="#2a2a2a"
                    borderRadius="full"
                    filter="blur(80px)"
                    opacity={0.15}
                    animate={{ scale: [1, 1.1, 1] }}
                    transition={{ duration: 6, repeat: Infinity, repeatType: "reverse" }}
                />

                <Box maxW="container.xl" mx="auto" position="relative" zIndex="1">
                    <Button
                        leftIcon={<ChevronLeftIcon />}
                        mb={6}
                        variant="outline"
                        color="#e2e2e2"
                        _hover={{ color: "#efefef", borderColor: "#efefef" }}
                        size="sm"
                        fontSize="sm"
                        onClick={() => navigate(-1)}
                    >
                        Назад
                    </Button>

                    <Grid
                        templateColumns={{ base: "1fr", md: "280px 1fr" }}
                        gap={{ base: 4, md: 8 }}
                        bg="linear-gradient(135deg, rgba(20, 20, 20, 0.9), rgba(255, 255, 255, 0.06))"
                        borderRadius="xl"
                        border="1px solid"
                        borderColor="rgba(255, 255, 255, 0.15)"
                        boxShadow="0 5px 20px rgba(0, 0, 0, 0.5)"
                        p={{ base: 4, md: 8 }}
                    >
                        <GridItem>
                            <Image
                                src={getImageUrl(director.image_url)}
                                fallbackSrc={getImageUrl()}
                                alt={director.name}
                                width={{ base: "100%", md: "280px" }}
                                height="auto"
                                objectFit="contain"
                                border="4px solid"
                                borderColor="#d9d9d9"
                                borderRadius="md"
                                boxShadow="0 5px 20px rgba(0, 0, 0, 0.5)"
                            />
                        </GridItem>

                        <GridItem>
                            <VStack align="start" spacing={6} w="full">
                                <Heading as="h1" size="lg" color="white">
                                    {director.name}
                                </Heading>

                                <Text color="whiteAlpha.800" fontSize="sm">
                                    {director.team_section === 'director'
                                        ? 'Режиссёр'
                                        : 'Художественный руководитель'}
                                </Text>

                                <Box w="full">
                                    <Heading as="h3" size="sm" display="flex" alignItems="center" color="white" mb={3}>
                                        <CFaUserTie mr={2} color="#d9d9d9" />
                                        О себе
                                    </Heading>
                                    <Text fontSize="md" color="gray.400" w="full">
                                        {director.description}
                                    </Text>
                                </Box>

                                <PerformanceCredits credits={director.performance_credits} performances={performances} />
                                {director.performance_credits === undefined && director.perfomances?.length > 0 && (
                                    <Box w="full" mt={6}>
                                        <Heading as="h3" size="sm" mb={3} display="flex" alignItems="center" color="white">
                                            <CFaTheaterMasks mr={2} color="#d9d9d9" />
                                            Поставленные спектакли
                                        </Heading>
                                        <Grid templateColumns="repeat(auto-fill, minmax(260px, 1fr))" gap={4}>
                                            {director.perfomances.map((perfomance, idx) => (
                                                <MotionBox
                                                    key={idx}
                                                    p={4}
                                                    minW={0}
                                                    overflow="visible"
                                                    border="1px solid"
                                                    borderColor="rgba(255, 255, 255, 0.12)"
                                                    borderRadius="md"
                                                    bg="linear-gradient(135deg, rgba(20, 20, 20, 0.9), rgba(255, 255, 255, 0.05))"
                                                    cursor="pointer"
                                                    whileHover={{
                                                        scale: 1.03,
                                                        boxShadow: "0 10px 25px rgba(255, 255, 255, 0.12)",
                                                        transition: { duration: 0.3 }
                                                    }}
                                                    whileTap={{
                                                        scale: 0.98,
                                                        transition: { duration: 0.1 }
                                                    }}
                                                    initial={{ scale: 1, boxShadow: "0 5px 20px rgba(0, 0, 0, 0.5)" }}
                                                    onClick={() => handlePerformanceClick(perfomance)}
                                                >
                                                    <Text
                                                        fontWeight="bold"
                                                        color="white"
                                                        fontSize="sm"
                                                        whiteSpace="normal"
                                                        wordBreak="break-word"
                                                    >
                                                        {perfomance}
                                                    </Text>
                                                    {director.years?.[idx] != null && director.years[idx] !== 0 && (
                                                        <Text fontSize="xs" color="gray.400" mt={1}>
                                                            Год: {director.years[idx]}
                                                        </Text>
                                                    )}
                                                    {!!director.team_name?.[idx] && (
                                                        <Text
                                                            as="div"
                                                            fontSize="xs"
                                                            color="gray.400"
                                                            mt={1}
                                                            whiteSpace="pre-wrap"
                                                            wordBreak="break-word"
                                                            overflow="visible"
                                                        >
                                                            Коллектив:{' '}
                                                            <Text as="span" color="gray.300">
                                                                {String(director.team_name[idx])}
                                                            </Text>
                                                        </Text>
                                                    )}
                                                </MotionBox>
                                            ))}
                                        </Grid>
                                    </Box>
                                )}
                            </VStack>
                        </GridItem>
                    </Grid>

                    <ReviewsSection type="director" targetId={Number(id)} />
                </Box>
            </Box>
            <Footer />

            {/* Модальное окно для ошибки */}
            <Modal isOpen={isOpen} onClose={onClose} isCentered size="md">
                <ModalOverlay bg="rgba(0, 0, 0, 0.8)" />
                <ModalContent
                    bg="#1a1a1a"
                    color="white"
                    borderRadius="xl"
                    border="1px solid"
                    borderColor="rgba(255, 255, 255, 0.15)"
                >
                    <ModalHeader>
                        <Flex align="center">
                            <CFaTheaterMasks mr={2} color="#d9d9d9" />
                            Спектакль не найден
                        </Flex>
                    </ModalHeader>
                    <ModalCloseButton />
                    <ModalBody>
                        <Text mb={4}>
                            К сожалению, спектакль <Text as="span" fontWeight="bold" color="#d9d9d9">"{notFoundPerformance}"</Text> не найден в нашей базе данных.
                        </Text>

                        <Text fontSize="sm" color="gray.400">
                            Спектакль может быть ещё не добавлен на сайт или был удалён из репертуара.
                        </Text>
                    </ModalBody>
                    <ModalFooter>
                        <Button
                            colorScheme="red"
                            mr={3}
                            onClick={onClose}
                            size="sm"
                        >
                            Понятно
                        </Button>
                        <Button
                            variant="ghost"
                            onClick={() => navigate('/performances')}
                            size="sm"
                            color="gray.400"
                            _hover={{ color: "white" }}
                        >
                            Посмотреть все спектакли
                        </Button>
                    </ModalFooter>
                </ModalContent>
            </Modal>
        </Box>
    );
};

export default DirectorDetail;