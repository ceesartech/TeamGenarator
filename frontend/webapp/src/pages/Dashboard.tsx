import {
  Box,
  Heading,
  Text,
  SimpleGrid,
  Stat,
  StatLabel,
  StatNumber,
  StatHelpText,
  Card,
  CardBody,
  CardHeader,
  Flex,
  Icon,
  useColorModeValue,
  Spinner,
  Alert,
  AlertIcon,
  Button,
  VStack,
  Badge,
  HStack,
} from '@chakra-ui/react'
import { Link } from 'react-router-dom'
import { FiCalendar, FiUsers, FiTrendingUp, FiZap, FiDollarSign } from 'react-icons/fi'
import { useMetadata, useAccountSummary, useHealth } from '../hooks/useApi'

interface StatCardProps {
  label: string
  value: string | number
  helpText?: string
  icon: React.ElementType
  colorScheme?: string
}

function StatCard({ label, value, helpText, icon, colorScheme = 'green' }: StatCardProps) {
  const bgColor = useColorModeValue('white', 'gray.800')
  const borderColor = useColorModeValue('gray.200', 'gray.700')

  return (
    <Card bg={bgColor} borderColor={borderColor}>
      <CardBody>
        <Flex align="center" gap={4}>
          <Box
            p={3}
            borderRadius="xl"
            bg={`${colorScheme}.100`}
            color={`${colorScheme}.500`}
          >
            <Icon as={icon} boxSize={6} />
          </Box>
          <Stat>
            <StatLabel color="gray.500">{label}</StatLabel>
            <StatNumber fontSize="2xl">{value}</StatNumber>
            {helpText && <StatHelpText mb={0}>{helpText}</StatHelpText>}
          </Stat>
        </Flex>
      </CardBody>
    </Card>
  )
}

export default function Dashboard() {
  const { data: metadata, isLoading: metaLoading, error: metaError } = useMetadata()
  const { data: account, isLoading: accountLoading } = useAccountSummary()
  const { data: health } = useHealth()

  const bgColor = useColorModeValue('white', 'gray.800')
  const borderColor = useColorModeValue('gray.200', 'gray.700')

  if (metaLoading) {
    return (
      <Flex justify="center" align="center" minH="400px">
        <Spinner size="xl" color="green.500" />
      </Flex>
    )
  }

  if (metaError) {
    return (
      <Alert status="error" borderRadius="lg">
        <AlertIcon />
        Failed to load FPL data. Please check your connection and try again.
      </Alert>
    )
  }

  const nextDeadline = metadata?.next_deadline
    ? new Date(metadata.next_deadline)
    : null
  const timeUntilDeadline = nextDeadline
    ? Math.max(0, Math.floor((nextDeadline.getTime() - Date.now()) / (1000 * 60 * 60)))
    : null

  return (
    <Box>
      {/* Header */}
      <Box mb={8}>
        <Heading size="lg" mb={2}>
          Dashboard
        </Heading>
        <Text color="gray.500">
          Welcome to FPL Optimizer - Your AI-powered team builder
        </Text>
      </Box>

      {/* Quick stats */}
      <SimpleGrid columns={{ base: 1, md: 2, lg: 4 }} spacing={4} mb={8}>
        <StatCard
          label="Current Gameweek"
          value={`GW${metadata?.current_gameweek || 1}`}
          helpText={metadata?.next_gameweek ? `Next: GW${metadata.next_gameweek}` : undefined}
          icon={FiCalendar}
          colorScheme="blue"
        />
        <StatCard
          label="Total Players"
          value={metadata?.total_players || 0}
          helpText="Available for selection"
          icon={FiUsers}
          colorScheme="purple"
        />
        <StatCard
          label="Time to Deadline"
          value={timeUntilDeadline !== null ? `${timeUntilDeadline}h` : 'N/A'}
          helpText={nextDeadline ? nextDeadline.toLocaleDateString() : undefined}
          icon={FiTrendingUp}
          colorScheme="orange"
        />
        <StatCard
          label="API Status"
          value={health?.models_loaded ? 'Ready' : 'Limited'}
          helpText={health?.version || 'v1.0.0'}
          icon={FiZap}
          colorScheme={health?.models_loaded ? 'green' : 'yellow'}
        />
      </SimpleGrid>

      {/* Account section */}
      {account ? (
        <Card bg={bgColor} borderColor={borderColor} mb={8}>
          <CardHeader>
            <Flex justify="space-between" align="center">
              <Box>
                <Heading size="md">{account.team_name}</Heading>
                <Text color="gray.500">{account.manager_name}</Text>
              </Box>
              <HStack>
                <Badge colorScheme="green" fontSize="md" px={3} py={1}>
                  {account.overall_points} pts
                </Badge>
                {account.overall_rank && (
                  <Badge colorScheme="blue" fontSize="md" px={3} py={1}>
                    Rank: {account.overall_rank.toLocaleString()}
                  </Badge>
                )}
              </HStack>
            </Flex>
          </CardHeader>
          <CardBody pt={0}>
            <SimpleGrid columns={{ base: 2, md: 4 }} spacing={4}>
              <Box>
                <Text color="gray.500" fontSize="sm">Bank</Text>
                <Text fontWeight="600" fontSize="lg">{account.bank.toFixed(1)}m</Text>
              </Box>
              <Box>
                <Text color="gray.500" fontSize="sm">Team Value</Text>
                <Text fontWeight="600" fontSize="lg">{account.team_value.toFixed(1)}m</Text>
              </Box>
              <Box>
                <Text color="gray.500" fontSize="sm">Free Transfers</Text>
                <Text fontWeight="600" fontSize="lg">{account.free_transfers}</Text>
              </Box>
              <Box>
                <Text color="gray.500" fontSize="sm">Active Chip</Text>
                <Text fontWeight="600" fontSize="lg">{account.active_chip || 'None'}</Text>
              </Box>
            </SimpleGrid>
          </CardBody>
        </Card>
      ) : !accountLoading ? (
        <Card bg={bgColor} borderColor={borderColor} mb={8}>
          <CardBody>
            <VStack spacing={4} py={4}>
              <Icon as={FiDollarSign} boxSize={12} color="gray.400" />
              <Text color="gray.500" textAlign="center">
                Connect your FPL account to see your team details
              </Text>
              <Button as={Link} to="/settings" colorScheme="green">
                Configure Account
              </Button>
            </VStack>
          </CardBody>
        </Card>
      ) : null}

      {/* Quick actions */}
      <SimpleGrid columns={{ base: 1, md: 2 }} spacing={4}>
        <Card
          bg={bgColor}
          borderColor={borderColor}
          _hover={{ borderColor: 'green.400', transform: 'translateY(-4px)' }}
          transition="all 0.2s"
          cursor="pointer"
          as={Link}
          to="/optimizer"
        >
          <CardBody>
            <Flex align="center" gap={4}>
              <Box
                p={4}
                borderRadius="xl"
                bg="green.500"
                color="white"
              >
                <Icon as={FiZap} boxSize={8} />
              </Box>
              <Box>
                <Heading size="md" mb={1}>Run Optimizer</Heading>
                <Text color="gray.500">
                  Generate your optimal squad using AI predictions
                </Text>
              </Box>
            </Flex>
          </CardBody>
        </Card>

        <Card
          bg={bgColor}
          borderColor={borderColor}
          _hover={{ borderColor: 'green.400', transform: 'translateY(-4px)' }}
          transition="all 0.2s"
          cursor="pointer"
          as={Link}
          to="/players"
        >
          <CardBody>
            <Flex align="center" gap={4}>
              <Box
                p={4}
                borderRadius="xl"
                bg="purple.500"
                color="white"
              >
                <Icon as={FiUsers} boxSize={8} />
              </Box>
              <Box>
                <Heading size="md" mb={1}>Browse Players</Heading>
                <Text color="gray.500">
                  Explore players and their expected points predictions
                </Text>
              </Box>
            </Flex>
          </CardBody>
        </Card>
      </SimpleGrid>

      {/* Teams reference */}
      <Card bg={bgColor} borderColor={borderColor} mt={8}>
        <CardHeader>
          <Heading size="md">Premier League Teams</Heading>
        </CardHeader>
        <CardBody pt={0}>
          <Flex flexWrap="wrap" gap={2}>
            {metadata?.teams.map((team) => (
              <Badge
                key={team.team_id}
                colorScheme="gray"
                px={3}
                py={1}
                borderRadius="md"
                fontSize="sm"
              >
                {team.short_name}
              </Badge>
            ))}
          </Flex>
        </CardBody>
      </Card>
    </Box>
  )
}

