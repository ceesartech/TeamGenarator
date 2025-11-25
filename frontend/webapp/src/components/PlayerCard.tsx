import {
  Box,
  Flex,
  Text,
  Badge,
  useColorModeValue,
  Icon,
  HStack,
  Tooltip,
} from '@chakra-ui/react'
import { FiStar, FiAlertCircle } from 'react-icons/fi'
import { Player, SquadPlayer } from '../api/client'

interface PlayerCardProps {
  player: Player | SquadPlayer
  showXpts?: boolean
  onClick?: () => void
  selected?: boolean
  compact?: boolean
}

const positionColors: Record<string, string> = {
  GK: 'yellow',
  DEF: 'blue',
  MID: 'green',
  FWD: 'red',
}

export default function PlayerCard({
  player,
  showXpts = true,
  onClick,
  selected = false,
  compact = false,
}: PlayerCardProps) {
  const bgColor = useColorModeValue(
    selected ? 'green.50' : 'white',
    selected ? 'green.900' : 'gray.800'
  )
  const borderColor = useColorModeValue(
    selected ? 'green.400' : 'gray.200',
    selected ? 'green.400' : 'gray.700'
  )

  const isSquadPlayer = 'is_captain' in player

  if (compact) {
    return (
      <Flex
        bg={bgColor}
        border="1px solid"
        borderColor={borderColor}
        borderRadius="lg"
        p={2}
        align="center"
        justify="space-between"
        cursor={onClick ? 'pointer' : 'default'}
        onClick={onClick}
        _hover={onClick ? { borderColor: 'green.400' } : undefined}
        transition="all 0.2s"
      >
        <HStack spacing={2}>
          <Badge colorScheme={positionColors[player.position]} size="sm">
            {player.position}
          </Badge>
          <Text fontWeight="500" fontSize="sm" noOfLines={1}>
            {player.web_name || player.name}
          </Text>
          {isSquadPlayer && (player as SquadPlayer).is_captain && (
            <Icon as={FiStar} color="yellow.400" boxSize={3} />
          )}
        </HStack>
        <HStack spacing={2}>
          {showXpts && player.expected_points && (
            <Text fontSize="sm" fontWeight="600" color="green.400">
              {player.expected_points.toFixed(1)}
            </Text>
          )}
          <Text fontSize="sm" color="gray.500">
            {player.price.toFixed(1)}m
          </Text>
        </HStack>
      </Flex>
    )
  }

  return (
    <Box
      bg={bgColor}
      border="1px solid"
      borderColor={borderColor}
      borderRadius="xl"
      p={4}
      cursor={onClick ? 'pointer' : 'default'}
      onClick={onClick}
      _hover={onClick ? { borderColor: 'green.400', transform: 'translateY(-2px)' } : undefined}
      transition="all 0.2s"
      position="relative"
    >
      {/* Captain badge */}
      {isSquadPlayer && (player as SquadPlayer).is_captain && (
        <Box position="absolute" top={2} right={2}>
          <Icon as={FiStar} color="yellow.400" boxSize={5} />
        </Box>
      )}

      {/* Position badge */}
      <Badge
        colorScheme={positionColors[player.position]}
        mb={2}
        fontSize="xs"
        px={2}
        py={0.5}
        borderRadius="md"
      >
        {player.position}
      </Badge>

      {/* Player name */}
      <Text fontWeight="600" fontSize="md" mb={1} noOfLines={1}>
        {player.web_name || player.name}
      </Text>

      {/* Club */}
      {player.club_name && (
        <Text fontSize="sm" color="gray.500" mb={2}>
          {player.club_name}
        </Text>
      )}

      {/* Stats row */}
      <Flex justify="space-between" align="center" mt={2}>
        <Text fontSize="lg" fontWeight="700" color="green.400">
          {player.price.toFixed(1)}m
        </Text>

        {showXpts && player.expected_points && (
          <Tooltip label="Expected points">
            <Box
              bg="green.500"
              color="white"
              px={2}
              py={1}
              borderRadius="md"
              fontWeight="600"
              fontSize="sm"
            >
              {player.expected_points.toFixed(1)} xPts
            </Box>
          </Tooltip>
        )}
      </Flex>

      {/* Additional stats */}
      {player.total_points !== undefined && (
        <Flex mt={3} gap={3} fontSize="xs" color="gray.500">
          <Text>Pts: {player.total_points}</Text>
          {player.form && <Text>Form: {player.form}</Text>}
          {player.selected_by_percent && (
            <Text>Own: {player.selected_by_percent}%</Text>
          )}
        </Flex>
      )}

      {/* News/injury indicator */}
      {player.news && (
        <Flex mt={2} align="center" gap={1} color="orange.400" fontSize="xs">
          <Icon as={FiAlertCircle} />
          <Text noOfLines={1}>{player.news}</Text>
        </Flex>
      )}
    </Box>
  )
}

