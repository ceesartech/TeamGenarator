import {
  Box,
  Flex,
  Text,
  SimpleGrid,
  useColorModeValue,
  Badge,
  VStack,
  HStack,
} from '@chakra-ui/react'
import { Squad, SquadPlayer } from '../api/client'
import PlayerCard from './PlayerCard'

interface SquadViewProps {
  squad: Squad
  showXpts?: boolean
  onPlayerClick?: (player: SquadPlayer) => void
}

export default function SquadView({
  squad,
  showXpts = true,
  onPlayerClick,
}: SquadViewProps) {
  const bgColor = useColorModeValue('white', 'gray.800')
  const borderColor = useColorModeValue('gray.200', 'gray.700')
  const pitchBg = useColorModeValue('green.50', 'green.900')

  // Group players by position
  const starters = squad.players.filter((p) => p.is_starter)
  const bench = squad.players.filter((p) => !p.is_starter)

  const startersByPosition = {
    GK: starters.filter((p) => p.position === 'GK'),
    DEF: starters.filter((p) => p.position === 'DEF'),
    MID: starters.filter((p) => p.position === 'MID'),
    FWD: starters.filter((p) => p.position === 'FWD'),
  }

  const benchSorted = [...bench].sort(
    (a, b) => (a.bench_order || 99) - (b.bench_order || 99)
  )

  return (
    <Box>
      {/* Squad summary */}
      <Flex mb={4} gap={4} flexWrap="wrap">
        <HStack>
          <Text fontWeight="500" color="gray.500">
            Total Value:
          </Text>
          <Text fontWeight="700">{squad.total_value.toFixed(1)}m</Text>
        </HStack>
        {squad.bank !== undefined && squad.bank > 0 && (
          <HStack>
            <Text fontWeight="500" color="gray.500">
              Bank:
            </Text>
            <Text fontWeight="700" color="green.400">
              {squad.bank.toFixed(1)}m
            </Text>
          </HStack>
        )}
        {squad.expected_points && (
          <HStack>
            <Text fontWeight="500" color="gray.500">
              Expected:
            </Text>
            <Badge colorScheme="green" fontSize="md" px={2}>
              {squad.expected_points.toFixed(1)} pts
            </Badge>
          </HStack>
        )}
      </Flex>

      {/* Pitch view */}
      <Box
        bg={pitchBg}
        borderRadius="2xl"
        p={6}
        mb={4}
        border="1px solid"
        borderColor={borderColor}
        position="relative"
        overflow="hidden"
      >
        {/* Pitch lines decoration */}
        <Box
          position="absolute"
          top="50%"
          left="50%"
          transform="translate(-50%, -50%)"
          w="120px"
          h="120px"
          border="2px solid"
          borderColor="whiteAlpha.300"
          borderRadius="full"
        />
        <Box
          position="absolute"
          top="50%"
          left={0}
          right={0}
          h="2px"
          bg="whiteAlpha.300"
        />

        <VStack spacing={6} position="relative" zIndex={1}>
          {/* Forwards */}
          <Flex justify="center" gap={4} flexWrap="wrap">
            {startersByPosition.FWD.map((player) => (
              <Box key={player.player_id} w={{ base: '100px', md: '140px' }}>
                <PlayerCard
                  player={player}
                  showXpts={showXpts}
                  compact
                  onClick={onPlayerClick ? () => onPlayerClick(player) : undefined}
                />
              </Box>
            ))}
          </Flex>

          {/* Midfielders */}
          <Flex justify="center" gap={4} flexWrap="wrap">
            {startersByPosition.MID.map((player) => (
              <Box key={player.player_id} w={{ base: '100px', md: '140px' }}>
                <PlayerCard
                  player={player}
                  showXpts={showXpts}
                  compact
                  onClick={onPlayerClick ? () => onPlayerClick(player) : undefined}
                />
              </Box>
            ))}
          </Flex>

          {/* Defenders */}
          <Flex justify="center" gap={4} flexWrap="wrap">
            {startersByPosition.DEF.map((player) => (
              <Box key={player.player_id} w={{ base: '100px', md: '140px' }}>
                <PlayerCard
                  player={player}
                  showXpts={showXpts}
                  compact
                  onClick={onPlayerClick ? () => onPlayerClick(player) : undefined}
                />
              </Box>
            ))}
          </Flex>

          {/* Goalkeeper */}
          <Flex justify="center" gap={4}>
            {startersByPosition.GK.map((player) => (
              <Box key={player.player_id} w={{ base: '100px', md: '140px' }}>
                <PlayerCard
                  player={player}
                  showXpts={showXpts}
                  compact
                  onClick={onPlayerClick ? () => onPlayerClick(player) : undefined}
                />
              </Box>
            ))}
          </Flex>
        </VStack>
      </Box>

      {/* Bench */}
      <Box
        bg={bgColor}
        borderRadius="xl"
        p={4}
        border="1px solid"
        borderColor={borderColor}
      >
        <Text fontWeight="600" mb={3} color="gray.500">
          Bench
        </Text>
        <SimpleGrid columns={{ base: 2, md: 4 }} spacing={3}>
          {benchSorted.map((player, idx) => (
            <Box key={player.player_id}>
              <Text fontSize="xs" color="gray.500" mb={1}>
                {idx + 1}
              </Text>
              <PlayerCard
                player={player}
                showXpts={showXpts}
                compact
                onClick={onPlayerClick ? () => onPlayerClick(player) : undefined}
              />
            </Box>
          ))}
        </SimpleGrid>
      </Box>
    </Box>
  )
}

