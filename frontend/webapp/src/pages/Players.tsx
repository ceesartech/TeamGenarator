import { useState, useMemo } from 'react'
import {
  Box,
  Heading,
  Text,
  Input,
  InputGroup,
  InputLeftElement,
  Select,
  SimpleGrid,
  Card,
  CardBody,
  Flex,
  HStack,
  useColorModeValue,
  Spinner,
  Alert,
  AlertIcon,
  Badge,
  Table,
  Thead,
  Tbody,
  Tr,
  Th,
  Td,
  TableContainer,
  IconButton,
  Tooltip,
  RangeSlider,
  RangeSliderTrack,
  RangeSliderFilledTrack,
  RangeSliderThumb,
  FormLabel,
  Icon,
} from '@chakra-ui/react'
import { FiSearch, FiGrid, FiList, FiTrendingUp } from 'react-icons/fi'
import { usePlayers, useMetadata } from '../hooks/useApi'
import PlayerCard from '../components/PlayerCard'

export default function Players() {
  const [search, setSearch] = useState('')
  const [position, setPosition] = useState('')
  const [priceRange, setPriceRange] = useState<[number, number]>([4, 15])
  const [viewMode, setViewMode] = useState<'grid' | 'table'>('grid')
  const [sortBy, setSortBy] = useState<'xpts' | 'price' | 'form' | 'points'>('xpts')

  const { data: metadata } = useMetadata()
  const { data: players, isLoading, error } = usePlayers({
    gameweek: metadata?.current_gameweek,
    limit: 500,
  })

  const bgColor = useColorModeValue('white', 'gray.800')
  const borderColor = useColorModeValue('gray.200', 'gray.700')

  // Filter and sort players
  const filteredPlayers = useMemo(() => {
    if (!players) return []

    let result = players.filter((p) => {
      // Search filter
      if (search) {
        const searchLower = search.toLowerCase()
        const matchesSearch =
          p.name.toLowerCase().includes(searchLower) ||
          p.web_name?.toLowerCase().includes(searchLower) ||
          p.club_name?.toLowerCase().includes(searchLower)
        if (!matchesSearch) return false
      }

      // Position filter
      if (position && p.position !== position) return false

      // Price filter
      if (p.price < priceRange[0] || p.price > priceRange[1]) return false

      return true
    })

    // Sort
    result.sort((a, b) => {
      switch (sortBy) {
        case 'xpts':
          return (b.expected_points || 0) - (a.expected_points || 0)
        case 'price':
          return b.price - a.price
        case 'form':
          return (b.form || 0) - (a.form || 0)
        case 'points':
          return (b.total_points || 0) - (a.total_points || 0)
        default:
          return 0
      }
    })

    return result
  }, [players, search, position, priceRange, sortBy])

  const positionColors: Record<string, string> = {
    GK: 'yellow',
    DEF: 'blue',
    MID: 'green',
    FWD: 'red',
  }

  if (error) {
    return (
      <Alert status="error" borderRadius="lg">
        <AlertIcon />
        Failed to load players. Please try again.
      </Alert>
    )
  }

  return (
    <Box>
      {/* Header */}
      <Box mb={8}>
        <Heading size="lg" mb={2}>
          Players
        </Heading>
        <Text color="gray.500">
          Browse all players with their expected points predictions
        </Text>
      </Box>

      {/* Filters */}
      <Card bg={bgColor} borderColor={borderColor} mb={6}>
        <CardBody>
          <SimpleGrid columns={{ base: 1, md: 2, lg: 4 }} spacing={4}>
            <InputGroup>
              <InputLeftElement pointerEvents="none">
                <FiSearch color="gray.400" />
              </InputLeftElement>
              <Input
                placeholder="Search players..."
                value={search}
                onChange={(e) => setSearch(e.target.value)}
              />
            </InputGroup>

            <Select
              placeholder="All positions"
              value={position}
              onChange={(e) => setPosition(e.target.value)}
            >
              <option value="GK">Goalkeepers</option>
              <option value="DEF">Defenders</option>
              <option value="MID">Midfielders</option>
              <option value="FWD">Forwards</option>
            </Select>

            <Select
              value={sortBy}
              onChange={(e) => setSortBy(e.target.value as typeof sortBy)}
            >
              <option value="xpts">Sort by xPts</option>
              <option value="price">Sort by Price</option>
              <option value="form">Sort by Form</option>
              <option value="points">Sort by Total Points</option>
            </Select>

            <HStack>
              <Tooltip label="Grid view">
                <IconButton
                  aria-label="Grid view"
                  icon={<FiGrid />}
                  variant={viewMode === 'grid' ? 'solid' : 'ghost'}
                  colorScheme={viewMode === 'grid' ? 'green' : 'gray'}
                  onClick={() => setViewMode('grid')}
                />
              </Tooltip>
              <Tooltip label="Table view">
                <IconButton
                  aria-label="Table view"
                  icon={<FiList />}
                  variant={viewMode === 'table' ? 'solid' : 'ghost'}
                  colorScheme={viewMode === 'table' ? 'green' : 'gray'}
                  onClick={() => setViewMode('table')}
                />
              </Tooltip>
            </HStack>
          </SimpleGrid>

          {/* Price range slider */}
          <Box mt={4}>
            <FormLabel fontSize="sm" color="gray.500">
              Price range: {priceRange[0].toFixed(1)}m - {priceRange[1].toFixed(1)}m
            </FormLabel>
            <RangeSlider
              min={3}
              max={16}
              step={0.5}
              value={priceRange}
              onChange={(val) => setPriceRange(val as [number, number])}
            >
              <RangeSliderTrack>
                <RangeSliderFilledTrack bg="green.400" />
              </RangeSliderTrack>
              <RangeSliderThumb index={0} />
              <RangeSliderThumb index={1} />
            </RangeSlider>
          </Box>
        </CardBody>
      </Card>

      {/* Results count */}
      <Flex justify="space-between" align="center" mb={4}>
        <Text color="gray.500">
          {filteredPlayers.length} players found
        </Text>
        <HStack spacing={2}>
          {['GK', 'DEF', 'MID', 'FWD'].map((pos) => {
            const count = filteredPlayers.filter((p) => p.position === pos).length
            return (
              <Badge key={pos} colorScheme={positionColors[pos]} variant="subtle">
                {pos}: {count}
              </Badge>
            )
          })}
        </HStack>
      </Flex>

      {/* Loading state */}
      {isLoading && (
        <Flex justify="center" py={12}>
          <Spinner size="xl" color="green.500" />
        </Flex>
      )}

      {/* Grid view */}
      {!isLoading && viewMode === 'grid' && (
        <SimpleGrid columns={{ base: 1, sm: 2, md: 3, lg: 4 }} spacing={4}>
          {filteredPlayers.map((player) => (
            <PlayerCard key={player.player_id} player={player} showXpts />
          ))}
        </SimpleGrid>
      )}

      {/* Table view */}
      {!isLoading && viewMode === 'table' && (
        <Card bg={bgColor} borderColor={borderColor}>
          <TableContainer>
            <Table variant="simple" size="sm">
              <Thead>
                <Tr>
                  <Th>Player</Th>
                  <Th>Pos</Th>
                  <Th>Team</Th>
                  <Th isNumeric>Price</Th>
                  <Th isNumeric>xPts</Th>
                  <Th isNumeric>Form</Th>
                  <Th isNumeric>Pts</Th>
                  <Th isNumeric>Own%</Th>
                </Tr>
              </Thead>
              <Tbody>
                {filteredPlayers.map((player) => (
                  <Tr key={player.player_id}>
                    <Td>
                      <Text fontWeight="500">{player.web_name || player.name}</Text>
                    </Td>
                    <Td>
                      <Badge colorScheme={positionColors[player.position]}>
                        {player.position}
                      </Badge>
                    </Td>
                    <Td>{player.club_name || '-'}</Td>
                    <Td isNumeric>{player.price.toFixed(1)}m</Td>
                    <Td isNumeric>
                      {player.expected_points ? (
                        <HStack justify="flex-end" spacing={1}>
                          <Icon as={FiTrendingUp} color="green.400" boxSize={3} />
                          <Text fontWeight="600" color="green.400">
                            {player.expected_points.toFixed(1)}
                          </Text>
                        </HStack>
                      ) : (
                        '-'
                      )}
                    </Td>
                    <Td isNumeric>{player.form || '-'}</Td>
                    <Td isNumeric>{player.total_points || '-'}</Td>
                    <Td isNumeric>{player.selected_by_percent?.toFixed(1)}%</Td>
                  </Tr>
                ))}
              </Tbody>
            </Table>
          </TableContainer>
        </Card>
      )}
    </Box>
  )
}

