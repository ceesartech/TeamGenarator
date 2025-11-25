import { ReactNode } from 'react'
import {
  Box,
  Flex,
  HStack,
  IconButton,
  useColorMode,
  useColorModeValue,
  Container,
  Text,
  Link as ChakraLink,
  Menu,
  MenuButton,
  MenuList,
  MenuItem,
  Badge,
  Spinner,
} from '@chakra-ui/react'
import { Link, useLocation } from 'react-router-dom'
import {
  FiSun,
  FiMoon,
  FiHome,
  FiZap,
  FiUsers,
  FiClock,
  FiSettings,
  FiMenu,
} from 'react-icons/fi'
import { useHealth, useMetadata } from '../hooks/useApi'

interface LayoutProps {
  children: ReactNode
}

interface NavItem {
  label: string
  path: string
  icon: ReactNode
}

const navItems: NavItem[] = [
  { label: 'Dashboard', path: '/', icon: <FiHome /> },
  { label: 'Optimizer', path: '/optimizer', icon: <FiZap /> },
  { label: 'Players', path: '/players', icon: <FiUsers /> },
  { label: 'History', path: '/history', icon: <FiClock /> },
  { label: 'Settings', path: '/settings', icon: <FiSettings /> },
]

function NavLink({ item, isActive }: { item: NavItem; isActive: boolean }) {
  const activeBg = useColorModeValue('green.50', 'whiteAlpha.100')
  const activeColor = useColorModeValue('green.600', 'accent.500')
  const hoverBg = useColorModeValue('gray.100', 'whiteAlpha.50')

  return (
    <ChakraLink
      as={Link}
      to={item.path}
      display="flex"
      alignItems="center"
      gap={2}
      px={4}
      py={2}
      borderRadius="lg"
      fontWeight={isActive ? '600' : '500'}
      color={isActive ? activeColor : 'inherit'}
      bg={isActive ? activeBg : 'transparent'}
      _hover={{
        bg: isActive ? activeBg : hoverBg,
        textDecoration: 'none',
      }}
      transition="all 0.2s"
    >
      {item.icon}
      <Text display={{ base: 'none', md: 'block' }}>{item.label}</Text>
    </ChakraLink>
  )
}

function Header() {
  const { colorMode, toggleColorMode } = useColorMode()
  const location = useLocation()
  const { data: metadata } = useMetadata()
  const { data: health, isLoading: healthLoading } = useHealth()

  const bgColor = useColorModeValue('white', 'gray.800')
  const borderColor = useColorModeValue('gray.200', 'gray.700')

  return (
    <Box
      as="header"
      position="sticky"
      top={0}
      zIndex={100}
      bg={bgColor}
      borderBottom="1px solid"
      borderColor={borderColor}
      backdropFilter="blur(10px)"
      opacity={0.98}
    >
      <Container maxW="container.xl">
        <Flex h="64px" alignItems="center" justifyContent="space-between">
          {/* Logo */}
          <HStack spacing={3}>
            <Box
              w={10}
              h={10}
              borderRadius="xl"
              bg="accent.500"
              display="flex"
              alignItems="center"
              justifyContent="center"
            >
              <Text fontWeight="bold" fontSize="xl" color="brand.500">
                F
              </Text>
            </Box>
            <Box display={{ base: 'none', sm: 'block' }}>
              <Text fontWeight="700" fontSize="lg" letterSpacing="-0.5px">
                FPL Optimizer
              </Text>
              {metadata && (
                <Text fontSize="xs" color="gray.500">
                  GW{metadata.current_gameweek}
                </Text>
              )}
            </Box>
          </HStack>

          {/* Desktop Navigation */}
          <HStack spacing={1} display={{ base: 'none', lg: 'flex' }}>
            {navItems.map((item) => (
              <NavLink
                key={item.path}
                item={item}
                isActive={location.pathname === item.path}
              />
            ))}
          </HStack>

          {/* Right side controls */}
          <HStack spacing={3}>
            {/* API Status */}
            <HStack spacing={2} display={{ base: 'none', md: 'flex' }}>
              {healthLoading ? (
                <Spinner size="xs" />
              ) : health?.status === 'healthy' ? (
                <Badge colorScheme="green" variant="subtle">
                  API Online
                </Badge>
              ) : (
                <Badge colorScheme="red" variant="subtle">
                  API Offline
                </Badge>
              )}
            </HStack>

            {/* Dark/Light mode toggle */}
            <IconButton
              aria-label="Toggle color mode"
              icon={colorMode === 'dark' ? <FiSun /> : <FiMoon />}
              onClick={toggleColorMode}
              variant="ghost"
              size="md"
            />

            {/* Mobile menu */}
            <Box display={{ base: 'block', lg: 'none' }}>
              <Menu>
                <MenuButton
                  as={IconButton}
                  icon={<FiMenu />}
                  variant="ghost"
                  aria-label="Menu"
                />
                <MenuList>
                  {navItems.map((item) => (
                    <MenuItem
                      key={item.path}
                      as={Link}
                      to={item.path}
                      icon={item.icon as React.ReactElement}
                    >
                      {item.label}
                    </MenuItem>
                  ))}
                </MenuList>
              </Menu>
            </Box>
          </HStack>
        </Flex>
      </Container>
    </Box>
  )
}

function Footer() {
  const borderColor = useColorModeValue('gray.200', 'gray.700')

  return (
    <Box
      as="footer"
      py={6}
      borderTop="1px solid"
      borderColor={borderColor}
      mt="auto"
    >
      <Container maxW="container.xl">
        <Flex
          direction={{ base: 'column', md: 'row' }}
          justify="space-between"
          align="center"
          gap={4}
        >
          <Text fontSize="sm" color="gray.500">
            FPL Optimizer - Built with OR-Tools, XGBoost, and React
          </Text>
          <HStack spacing={4} fontSize="sm" color="gray.500">
            <ChakraLink href="https://github.com/ceesartech/FantasyTeamGenerator" isExternal>
              GitHub
            </ChakraLink>
            <Text>v1.0.0</Text>
          </HStack>
        </Flex>
      </Container>
    </Box>
  )
}

export default function Layout({ children }: LayoutProps) {
  const bgColor = useColorModeValue('gray.50', 'gray.900')

  return (
    <Flex direction="column" minH="100vh" bg={bgColor}>
      <Header />
      <Box as="main" flex="1" py={8}>
        <Container maxW="container.xl">{children}</Container>
      </Box>
      <Footer />
    </Flex>
  )
}

