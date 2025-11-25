import { useState } from 'react'
import {
  Box,
  Heading,
  Text,
  Card,
  CardBody,
  CardHeader,
  VStack,
  HStack,
  Badge,
  useColorModeValue,
  Spinner,
  Select,
  Flex,
  Icon,
} from '@chakra-ui/react'
import { FiCalendar } from 'react-icons/fi'
import { useSquad, useMetadata } from '../hooks/useApi'
import SquadView from '../components/SquadView'

export default function History() {
  const { data: metadata } = useMetadata()
  const [selectedGW, setSelectedGW] = useState(metadata?.current_gameweek || 1)
  const [variant, setVariant] = useState('user_specified')

  const { data: squad, isLoading, isError } = useSquad(selectedGW, variant)

  const bgColor = useColorModeValue('white', 'gray.800')
  const borderColor = useColorModeValue('gray.200', 'gray.700')

  // Generate gameweek options
  const gwOptions = Array.from(
    { length: metadata?.current_gameweek || 38 },
    (_, i) => i + 1
  ).reverse()

  return (
    <Box>
      {/* Header */}
      <Box mb={8}>
        <Heading size="lg" mb={2}>
          Optimization History
        </Heading>
        <Text color="gray.500">
          View previously optimized squads and their results
        </Text>
      </Box>

      {/* Filters */}
      <Card bg={bgColor} borderColor={borderColor} mb={6}>
        <CardBody>
          <Flex gap={4} flexWrap="wrap">
            <Box flex="1" minW="200px">
              <Text mb={2} fontSize="sm" fontWeight="500" color="gray.500">
                Gameweek
              </Text>
              <Select
                value={selectedGW}
                onChange={(e) => setSelectedGW(Number(e.target.value))}
              >
                {gwOptions.map((gw) => (
                  <option key={gw} value={gw}>
                    GW{gw}
                  </option>
                ))}
              </Select>
            </Box>
            <Box flex="1" minW="200px">
              <Text mb={2} fontSize="sm" fontWeight="500" color="gray.500">
                Variant
              </Text>
              <Select
                value={variant}
                onChange={(e) => setVariant(e.target.value)}
              >
                <option value="user_specified">User Specified</option>
                <option value="default">Default</option>
                <option value="aggressive">Aggressive</option>
                <option value="conservative">Conservative</option>
              </Select>
            </Box>
          </Flex>
        </CardBody>
      </Card>

      {/* Loading state */}
      {isLoading && (
        <Flex justify="center" py={12}>
          <Spinner size="xl" color="green.500" />
        </Flex>
      )}

      {/* No data state */}
      {isError && (
        <Card bg={bgColor} borderColor={borderColor}>
          <CardBody>
            <VStack spacing={4} py={8}>
              <Icon as={FiCalendar} boxSize={12} color="gray.400" />
              <Text color="gray.500" textAlign="center">
                No optimization found for GW{selectedGW} ({variant})
              </Text>
              <Text color="gray.400" fontSize="sm" textAlign="center">
                Run an optimization from the Optimizer page to save results here.
              </Text>
            </VStack>
          </CardBody>
        </Card>
      )}

      {/* Squad display */}
      {squad && !isError && (
        <VStack spacing={6} align="stretch">
          {/* Summary card */}
          <Card bg={bgColor} borderColor={borderColor}>
            <CardHeader>
              <Flex justify="space-between" align="center">
                <HStack>
                  <Icon as={FiCalendar} />
                  <Heading size="md">GW{selectedGW} - {variant}</Heading>
                </HStack>
                <HStack>
                  {'meta' in squad && (squad as any).meta?.objective && (
                    <Badge colorScheme="green" fontSize="lg" px={3} py={1}>
                      {(squad as any).meta.objective.toFixed(1)} xPts
                    </Badge>
                  )}
                </HStack>
              </Flex>
            </CardHeader>
            <CardBody pt={0}>
              {'meta' in squad && (
                <Flex gap={6} flexWrap="wrap" fontSize="sm" color="gray.500">
                  <Text>
                    Budget: {(squad as any).meta?.budget || 100}m
                  </Text>
                  <Text>
                    Discount: {(squad as any).meta?.discount || 0.92}
                  </Text>
                  <Text>
                    Horizon: {(squad as any).meta?.horizon || 6} weeks
                  </Text>
                </Flex>
              )}
            </CardBody>
          </Card>

          {/* Squad view - convert DynamoDB format to Squad type */}
          {'players' in squad && Array.isArray((squad as any).players) && (
            <SquadView
              squad={{
                players: (squad as any).players.map((p: any, i: number) => ({
                  player_id: p.player_id,
                  name: p.name,
                  club_id: p.club_id || 0,
                  position: p.position,
                  price: Number(p.price) || 0,
                  is_captain:
                    'captaincy' in squad &&
                    Object.values((squad as any).captaincy).includes(p.player_id),
                  is_vice_captain: false,
                  is_starter: i < 11,
                  bench_order: i >= 11 ? i - 10 : undefined,
                })),
                total_value: (squad as any).players.reduce(
                  (sum: number, p: any) => sum + (Number(p.price) || 0),
                  0
                ),
                expected_points: (squad as any).meta?.objective,
              }}
              showXpts={false}
            />
          )}

          {/* Captaincy display */}
          {'captaincy' in squad && Object.keys((squad as any).captaincy).length > 0 && (
            <Card bg={bgColor} borderColor={borderColor}>
              <CardHeader>
                <Heading size="md">Captain Selection</Heading>
              </CardHeader>
              <CardBody pt={0}>
                <Flex gap={2} flexWrap="wrap">
                  {Object.entries((squad as any).captaincy).map(([week, playerId]) => {
                    const player = (squad as any).players?.find(
                      (p: any) => p.player_id === playerId
                    )
                    return (
                      <Badge key={week} colorScheme="yellow" px={3} py={1}>
                        GW{week}: {player?.name || `#${playerId}`}
                      </Badge>
                    )
                  })}
                </Flex>
              </CardBody>
            </Card>
          )}
        </VStack>
      )}
    </Box>
  )
}

