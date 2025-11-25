import { useState, useEffect } from 'react'
import {
  Box,
  Heading,
  Text,
  Card,
  CardBody,
  CardHeader,
  VStack,
  HStack,
  FormControl,
  FormLabel,
  NumberInput,
  NumberInputField,
  NumberInputStepper,
  NumberIncrementStepper,
  NumberDecrementStepper,
  Input,
  Button,
  useColorModeValue,
  Badge,
  Divider,
  Icon,
  Alert,
  AlertIcon,
  AlertTitle,
  AlertDescription,
  useToast,
  Modal,
  ModalOverlay,
  ModalContent,
  ModalHeader,
  ModalBody,
  ModalFooter,
  ModalCloseButton,
  useDisclosure,
  Spinner,
  Flex,
  Tooltip,
  Progress,
  Tag,
  TagLabel,
  TagLeftIcon,
  Wrap,
  WrapItem,
  SimpleGrid,
  Stat,
  StatLabel,
  StatNumber,
  StatHelpText,
  CircularProgress,
  CircularProgressLabel,
  List,
  ListItem,
  ListIcon,
  Switch,
} from '@chakra-ui/react'
import { 
  FiPlay, 
  FiCheck, 
  FiTrendingUp,
  FiTarget,
  FiStar,
  FiZap,
  FiInfo,
  FiThumbsUp,
  FiThumbsDown,
  FiRefreshCw,
  FiArrowRight,
  FiExternalLink,
} from 'react-icons/fi'
import { useMetadata } from '../hooks/useApi'
import api, { 
  SmartOptimizeRequest, 
  SmartOptimizeResponse, 
  ChipRecommendation,
  ChipType,
  OptimizationSuggestions,
  PlayerSuggestion,
} from '../api/client'
import SquadView from '../components/SquadView'

const SESSION_TOKEN_KEY = 'fpl_session_token'

const CHIP_LABELS: Record<ChipType, string> = {
  'wildcard': 'Wildcard',
  'freehit': 'Free Hit',
  '3xc': 'Triple Captain',
  'bboost': 'Bench Boost',
}

const CHIP_COLORS: Record<ChipType, string> = {
  'wildcard': 'purple',
  'freehit': 'blue',
  '3xc': 'orange',
  'bboost': 'green',
}

const URGENCY_COLORS: Record<string, string> = {
  'none': 'green',
  'low': 'green',
  'medium': 'yellow',
  'high': 'orange',
  'critical': 'red',
}

export default function Optimizer() {
  const cardBg = useColorModeValue('white', 'gray.800')
  const borderColor = useColorModeValue('gray.200', 'gray.700')
  const toast = useToast()
  const { isOpen, onOpen, onClose } = useDisclosure()

  const { data: metadata } = useMetadata()

  // Suggestions state
  const [suggestions, setSuggestions] = useState<OptimizationSuggestions | null>(null)
  const [isLoadingSuggestions, setIsLoadingSuggestions] = useState(false)
  const [useSuggestions, setUseSuggestions] = useState(true)

  // Form state
  const [budget, setBudget] = useState(100.0)
  const [horizon, setHorizon] = useState(6)
  const [discount, setDiscount] = useState(0.92)
  const [freeTransfers, setFreeTransfers] = useState(1)
  const [forceNames, setForceNames] = useState<string[]>([])
  const [nameInput, setNameInput] = useState('')
  const [excludeIds, setExcludeIds] = useState<number[]>([])
  const [isApplying, setIsApplying] = useState(false)
  const considerChips = true

  // Optimization state
  const [isOptimizing, setIsOptimizing] = useState(false)
  const [result, setResult] = useState<SmartOptimizeResponse | null>(null)
  const [isConnected, setIsConnected] = useState(false)


  // Load session token and defaults
  useEffect(() => {
    const token = localStorage.getItem(SESSION_TOKEN_KEY)
    if (token) {
      // Verify the session is still valid before assuming connected
      verifySessionAndLoadSuggestions()
    }

    const savedBudget = localStorage.getItem('fpl_default_budget')
    const savedHorizon = localStorage.getItem('fpl_default_horizon')
    const savedDiscount = localStorage.getItem('fpl_default_discount')

    if (savedBudget) setBudget(parseFloat(savedBudget))
    if (savedHorizon) setHorizon(parseInt(savedHorizon))
    if (savedDiscount) setDiscount(parseFloat(savedDiscount))
  }, [])

  const verifySessionAndLoadSuggestions = async () => {
    try {
      // First verify the session is valid
      const status = await api.getAccountStatus()
      if (status.configured && status.team_id) {
        setIsConnected(true)
        loadSuggestions()
      } else {
        // Session invalid
        localStorage.removeItem(SESSION_TOKEN_KEY)
        setIsConnected(false)
        toast({
          title: 'Session Not Found',
          description: 'Please reconnect your FPL account in Settings',
          status: 'warning',
          duration: 5000,
        })
      }
    } catch (error) {
      console.error('Session verification failed:', error)
      localStorage.removeItem(SESSION_TOKEN_KEY)
      setIsConnected(false)
    }
  }

  // Apply suggestions when loaded
  useEffect(() => {
    if (suggestions && useSuggestions) {
      setBudget(suggestions.budget)
      setHorizon(suggestions.suggested_horizon)
      setDiscount(suggestions.suggested_discount)
      setFreeTransfers(suggestions.free_transfers)
      
      // Auto-exclude players to sell
      const sellIds = suggestions.players_to_sell
        .filter(p => p.priority <= 2)
        .map(p => p.player_id)
      setExcludeIds(sellIds)
    }
  }, [suggestions, useSuggestions])

  const loadSuggestions = async () => {
    setIsLoadingSuggestions(true)
    try {
      const data = await api.getSuggestions()
      setSuggestions(data)
    } catch (error: unknown) {
      console.error('Failed to load suggestions:', error)
      
      // Check if session is invalid (backend restarted or token expired)
      const axiosError = error as { response?: { status?: number; data?: { detail?: string } } }
      const status = axiosError?.response?.status
      if (status === 400 || status === 401 || status === 503) {
        // Session invalid - clear it and show reconnect message
        localStorage.removeItem(SESSION_TOKEN_KEY)
        setIsConnected(false)
        toast({
          title: 'Session Expired',
          description: 'Please reconnect your FPL account in Settings',
          status: 'warning',
          duration: 5000,
        })
      }
    } finally {
      setIsLoadingSuggestions(false)
    }
  }

  const handleAddName = () => {
    if (nameInput.trim() && !forceNames.includes(nameInput.trim())) {
      setForceNames([...forceNames, nameInput.trim()])
      setNameInput('')
    }
  }

  const handleRemoveName = (name: string) => {
    setForceNames(forceNames.filter((n) => n !== name))
  }

  // Core optimization function that accepts optional override values
  const runOptimization = async (
    overrides?: {
      budgetVal?: number
      horizonVal?: number
      discountVal?: number
      freeTransfersVal?: number
      excludeIdsVal?: number[]
    },
    autoApply = false
  ) => {
    if (!metadata?.current_gameweek) {
      toast({
        title: 'Cannot optimize',
        description: 'Could not determine current gameweek',
        status: 'error',
        duration: 3000,
      })
      return
    }

    setIsOptimizing(true)
    setResult(null)

    try {
      const request: SmartOptimizeRequest = {
        gameweek: metadata.next_gameweek || metadata.current_gameweek,
        variant: 'ui_optimization',
        budget: overrides?.budgetVal ?? budget,
        horizon: overrides?.horizonVal ?? horizon,
        discount: overrides?.discountVal ?? discount,
        free_transfers: Math.max(0, overrides?.freeTransfersVal ?? freeTransfers),
        transfer_cost: 4,
        must_include_ids: [],
        must_exclude_ids: (overrides?.excludeIdsVal ?? excludeIds).filter(id => typeof id === 'number' && id > 0),
        force_names: forceNames.length > 0 ? forceNames : undefined,
        consider_chips: considerChips,
      }

      console.log('Optimization request:', request)
      const response = await api.optimizeSmart(request)
      setResult(response)

      console.log('Optimization response:', response)
      console.log('Transfer plan:', response.transfer_plan)

      toast({
        title: 'Optimization Complete',
        description: `Found squad with ${response.meta.objective_value.toFixed(1)} expected points`,
        status: 'success',
        duration: 5000,
      })

      // If auto-apply is enabled and there are transfers, open the confirmation modal
      if (autoApply) {
        if (response.transfer_plan && response.transfer_plan.transfer_count > 0) {
          console.log('Opening modal for transfers:', response.transfer_plan.transfer_count)
          onOpen()
        } else {
          toast({
            title: 'No Transfers Needed',
            description: 'Your team is already optimal!',
            status: 'info',
            duration: 5000,
          })
        }
      }
    } catch (error: any) {
      console.error('Optimization error:', error)
      // Extract detailed error message
      let errorMsg = 'An error occurred during optimization'
      if (error?.response?.data?.detail) {
        const detail = error.response.data.detail
        if (Array.isArray(detail)) {
          // Pydantic validation errors
          errorMsg = detail.map((e: any) => `${e.loc?.join('.')}: ${e.msg}`).join(', ')
        } else if (typeof detail === 'string') {
          errorMsg = detail
        }
      } else if (error?.message) {
        errorMsg = error.message
      }
      console.error('Error details:', error?.response?.data)
      toast({
        title: 'Optimization Failed',
        description: errorMsg,
        status: 'error',
        duration: 8000,
        isClosable: true,
      })
    } finally {
      setIsOptimizing(false)
    }
  }

  const handleOptimize = async () => {
    await runOptimization(undefined, false)
  }

  // Quick Apply: Optimize and immediately show apply dialog
  const handleQuickApply = async () => {
    if (!suggestions) {
      toast({
        title: 'No suggestions available',
        description: 'Please wait for team analysis to load',
        status: 'warning',
        duration: 3000,
      })
      return
    }

    // Auto-exclude injured/suspended players
    const sellIds = suggestions.players_to_sell
      .filter(p => p.priority <= 2)
      .map(p => p.player_id)

    // Update UI state for display
    setBudget(suggestions.budget)
    setHorizon(suggestions.suggested_horizon)
    setDiscount(suggestions.suggested_discount)
    setFreeTransfers(suggestions.free_transfers)
    setExcludeIds(sellIds)

    // Run optimization with the suggestion values directly (don't rely on state)
    await runOptimization({
      budgetVal: suggestions.budget,
      horizonVal: suggestions.suggested_horizon,
      discountVal: suggestions.suggested_discount,
      freeTransfersVal: suggestions.free_transfers,
      excludeIdsVal: sellIds,
    }, true)
  }

  const ChipRecommendationCard = ({ rec }: { rec: ChipRecommendation }) => (
    <Card size="sm" bg={cardBg} borderColor={borderColor} borderWidth={1}>
      <CardBody>
        <HStack justify="space-between" mb={2}>
          <Tag colorScheme={CHIP_COLORS[rec.chip]} size="lg">
            <TagLeftIcon as={FiZap} />
            <TagLabel>{CHIP_LABELS[rec.chip]}</TagLabel>
          </Tag>
          <Badge colorScheme="gray">GW{rec.recommended_gameweek}</Badge>
        </HStack>
        <Text fontSize="sm" color="gray.500" mb={2}>
          {rec.reason}
        </Text>
        <HStack justify="space-between">
          <HStack>
            <Icon as={FiTrendingUp} color="green.500" />
            <Text fontSize="sm" fontWeight="bold" color="green.500">
              +{rec.expected_points_gain.toFixed(1)} pts
            </Text>
          </HStack>
          <Tooltip label="Confidence score">
            <Progress
              value={rec.confidence * 100}
              size="sm"
              colorScheme={rec.confidence >= 0.7 ? 'green' : rec.confidence >= 0.4 ? 'yellow' : 'red'}
              w="60px"
              borderRadius="full"
            />
          </Tooltip>
        </HStack>
      </CardBody>
    </Card>
  )

  const PlayerSuggestionItem = ({ player, showAction = true }: { player: PlayerSuggestion; showAction?: boolean }) => (
    <HStack justify="space-between" py={1}>
      <HStack>
        <Badge colorScheme="gray" fontSize="xs">{player.position}</Badge>
        <Text fontSize="sm" fontWeight="medium">{player.name}</Text>
        <Text fontSize="xs" color="gray.500">{player.price}m</Text>
      </HStack>
      <HStack>
        {showAction && (
          <Badge 
            colorScheme={player.action === 'keep' ? 'green' : player.action === 'sell' ? 'red' : 'blue'}
            fontSize="xs"
          >
            {player.action}
          </Badge>
        )}
        <Tooltip label={player.reason}>
          <Icon as={FiInfo} color="gray.400" cursor="pointer" />
        </Tooltip>
      </HStack>
    </HStack>
  )

  return (
    <Box>
      <VStack spacing={6} align="stretch">
        <Box>
          <Heading size="lg" mb={2}>Squad Optimizer</Heading>
          <Text color="gray.500">
            Find the optimal squad using advanced optimization
            {metadata?.next_gameweek && ` for Gameweek ${metadata.next_gameweek}`}
          </Text>
        </Box>

        {/* Connection Status */}
        {!isConnected && (
          <Alert status="info" borderRadius="md">
            <AlertIcon />
            <Box>
              <AlertTitle>Connect Your FPL Account</AlertTitle>
              <AlertDescription>
                Go to Settings to connect your FPL account for personalized optimization and to apply transfers
              </AlertDescription>
            </Box>
          </Alert>
        )}

        {/* Smart Suggestions */}
        {isConnected && (
          <Card bg={cardBg} borderColor={borderColor}>
            <CardHeader>
              <HStack justify="space-between">
                <HStack>
                  <Icon as={FiTarget} boxSize={5} color="purple.500" />
                  <Heading size="md">Team Analysis</Heading>
                </HStack>
                <HStack>
                  <Button
                    size="sm"
                    leftIcon={<Icon as={FiRefreshCw} />}
                    variant="ghost"
                    onClick={loadSuggestions}
                    isLoading={isLoadingSuggestions}
                  >
                    Refresh
                  </Button>
                  <HStack>
                    <Text fontSize="sm">Use suggestions</Text>
                    <Switch
                      isChecked={useSuggestions}
                      onChange={(e) => setUseSuggestions(e.target.checked)}
                      colorScheme="green"
                    />
                  </HStack>
                </HStack>
              </HStack>
            </CardHeader>
            <CardBody>
              {isLoadingSuggestions ? (
                <Flex justify="center" py={8}>
                  <Spinner size="lg" color="green.500" />
                </Flex>
              ) : suggestions ? (
                <VStack spacing={4} align="stretch">
                  {/* Summary */}
                  <Alert 
                    status={suggestions.team_health_score >= 70 ? 'success' : suggestions.team_health_score >= 50 ? 'warning' : 'error'}
                    borderRadius="md"
                  >
                    <AlertIcon />
                    <Box flex="1">
                      <Text fontWeight="bold">{suggestions.summary}</Text>
                    </Box>
                    <CircularProgress 
                      value={suggestions.team_health_score} 
                      color={suggestions.team_health_score >= 70 ? 'green.400' : suggestions.team_health_score >= 50 ? 'yellow.400' : 'red.400'}
                      size="50px"
                    >
                      <CircularProgressLabel fontSize="xs">
                        {Math.round(suggestions.team_health_score)}%
                      </CircularProgressLabel>
                    </CircularProgress>
                  </Alert>

                  {/* Key Stats */}
                  <SimpleGrid columns={{ base: 2, md: 4 }} spacing={4}>
                    <Stat>
                      <StatLabel>Budget</StatLabel>
                      <StatNumber>{suggestions.budget.toFixed(1)}m</StatNumber>
                      <StatHelpText>Team + Bank</StatHelpText>
                    </Stat>
                    <Stat>
                      <StatLabel>Free Transfers</StatLabel>
                      <StatNumber>{suggestions.free_transfers}</StatNumber>
                      <StatHelpText>Available</StatHelpText>
                    </Stat>
                    <Stat>
                      <StatLabel>Urgency</StatLabel>
                      <StatNumber>
                        <Badge colorScheme={URGENCY_COLORS[suggestions.transfer_urgency]} fontSize="md">
                          {suggestions.transfer_urgency}
                        </Badge>
                      </StatNumber>
                      <StatHelpText>{suggestions.recommended_transfers} recommended</StatHelpText>
                    </Stat>
                    <Stat>
                      <StatLabel>Max Hits</StatLabel>
                      <StatNumber>{suggestions.max_hits_recommended}</StatNumber>
                      <StatHelpText>Recommended limit</StatHelpText>
                    </Stat>
                  </SimpleGrid>

                  <Divider />

                  {/* Player Suggestions */}
                  <SimpleGrid columns={{ base: 1, md: 3 }} spacing={4}>
                    {/* Players to Sell */}
                    {suggestions.players_to_sell.length > 0 && (
                      <Box>
                        <HStack mb={2}>
                          <Icon as={FiThumbsDown} color="red.500" />
                          <Text fontWeight="bold" color="red.500">Consider Selling</Text>
                        </HStack>
                        <VStack align="stretch" spacing={1}>
                          {suggestions.players_to_sell.slice(0, 4).map((p) => (
                            <PlayerSuggestionItem key={p.player_id} player={p} showAction={false} />
                          ))}
                        </VStack>
                      </Box>
                    )}

                    {/* Players to Keep */}
                    {suggestions.players_to_keep.length > 0 && (
                      <Box>
                        <HStack mb={2}>
                          <Icon as={FiThumbsUp} color="green.500" />
                          <Text fontWeight="bold" color="green.500">Definitely Keep</Text>
                        </HStack>
                        <VStack align="stretch" spacing={1}>
                          {suggestions.players_to_keep.slice(0, 4).map((p) => (
                            <PlayerSuggestionItem key={p.player_id} player={p} showAction={false} />
                          ))}
                        </VStack>
                      </Box>
                    )}

                    {/* Captain Picks */}
                    {suggestions.captain_picks.length > 0 && (
                      <Box>
                        <HStack mb={2}>
                          <Icon as={FiStar} color="yellow.500" />
                          <Text fontWeight="bold" color="yellow.500">Captain Picks</Text>
                        </HStack>
                        <VStack align="stretch" spacing={1}>
                          {suggestions.captain_picks.map((p) => (
                            <PlayerSuggestionItem key={p.player_id} player={p} showAction={false} />
                          ))}
                        </VStack>
                      </Box>
                    )}
                  </SimpleGrid>

                  {/* Chip Suggestion */}
                  {suggestions.chip_to_consider && (
                    <Alert status="info" borderRadius="md">
                      <AlertIcon />
                      <Box>
                        <AlertTitle>Chip Recommendation: {suggestions.chip_to_consider}</AlertTitle>
                        <AlertDescription>{suggestions.chip_reason}</AlertDescription>
                      </Box>
                    </Alert>
                  )}

                  <Divider />

                  {/* Quick Apply Button */}
                  <Box textAlign="center">
                    <Button
                      colorScheme="green"
                      size="lg"
                      leftIcon={isOptimizing ? <Spinner size="sm" /> : <Icon as={FiZap} />}
                      onClick={handleQuickApply}
                      isDisabled={isOptimizing || suggestions.transfer_urgency === 'none'}
                    >
                      {isOptimizing ? 'Optimizing...' : 'Quick Optimize & Apply'}
                    </Button>
                    <Text fontSize="sm" color="gray.500" mt={2}>
                      One-click: Optimize with suggested settings and apply to FPL
                    </Text>
                  </Box>
                </VStack>
              ) : (
                <Text color="gray.500" textAlign="center" py={4}>
                  Unable to load team analysis. Make sure your account is connected.
                </Text>
              )}
            </CardBody>
          </Card>
        )}

        {/* Configuration */}
        <Card bg={cardBg} borderColor={borderColor}>
          <CardHeader>
            <HStack>
              <Icon as={FiTarget} boxSize={5} color="green.500" />
              <Heading size="md">Optimization Settings</Heading>
            </HStack>
          </CardHeader>
          <CardBody>
            <VStack spacing={4} align="stretch">
              <HStack spacing={4} wrap="wrap">
                <FormControl maxW="150px">
                  <FormLabel fontSize="sm">Budget (m)</FormLabel>
                  <NumberInput
                    value={budget}
                    onChange={(_, val) => setBudget(val || 100)}
                    min={50}
                    max={120}
                    step={0.5}
                    precision={1}
                    size="sm"
                  >
                    <NumberInputField />
                    <NumberInputStepper>
                      <NumberIncrementStepper />
                      <NumberDecrementStepper />
                    </NumberInputStepper>
                  </NumberInput>
                </FormControl>

                <FormControl maxW="150px">
                  <FormLabel fontSize="sm">Horizon (GWs)</FormLabel>
                  <NumberInput
                    value={horizon}
                    onChange={(_, val) => setHorizon(val || 6)}
                    min={1}
                    max={10}
                    size="sm"
                  >
                    <NumberInputField />
                    <NumberInputStepper>
                      <NumberIncrementStepper />
                      <NumberDecrementStepper />
                    </NumberInputStepper>
                  </NumberInput>
                </FormControl>

                <FormControl maxW="150px">
                  <FormLabel fontSize="sm">Discount</FormLabel>
                  <NumberInput
                    value={discount}
                    onChange={(_, val) => setDiscount(val || 0.92)}
                    min={0.5}
                    max={1.0}
                    step={0.01}
                    precision={2}
                    size="sm"
                  >
                    <NumberInputField />
                    <NumberInputStepper>
                      <NumberIncrementStepper />
                      <NumberDecrementStepper />
                    </NumberInputStepper>
                  </NumberInput>
                </FormControl>

                <FormControl maxW="150px">
                  <FormLabel fontSize="sm">Free Transfers</FormLabel>
                  <NumberInput
                    value={freeTransfers}
                    onChange={(_, val) => setFreeTransfers(val || 1)}
                    min={0}
                    max={15}
                    size="sm"
                  >
                    <NumberInputField />
                    <NumberInputStepper>
                      <NumberIncrementStepper />
                      <NumberDecrementStepper />
                    </NumberInputStepper>
                  </NumberInput>
                </FormControl>
              </HStack>

              <Divider />

              <FormControl>
                <FormLabel fontSize="sm">Must Include Players (by name)</FormLabel>
                <HStack>
                  <Input
                    value={nameInput}
                    onChange={(e) => setNameInput(e.target.value)}
                    placeholder="e.g. Salah, Haaland"
                    size="sm"
                    onKeyPress={(e) => e.key === 'Enter' && handleAddName()}
                  />
                  <Button size="sm" onClick={handleAddName}>
                    Add
                  </Button>
                </HStack>
                {forceNames.length > 0 && (
                  <Wrap mt={2}>
                    {forceNames.map((name) => (
                      <WrapItem key={name}>
                        <Tag
                          colorScheme="green"
                          size="sm"
                          cursor="pointer"
                          onClick={() => handleRemoveName(name)}
                        >
                          {name} x
                        </Tag>
                      </WrapItem>
                    ))}
                  </Wrap>
                )}
              </FormControl>

              {excludeIds.length > 0 && (
                <Alert status="info" borderRadius="md" size="sm">
                  <AlertIcon />
                  <Text fontSize="sm">
                    {excludeIds.length} player(s) will be excluded based on suggestions
                  </Text>
                </Alert>
              )}

              <Button
                colorScheme="green"
                size="lg"
                leftIcon={isOptimizing ? <Spinner size="sm" /> : <Icon as={FiPlay} />}
                onClick={handleOptimize}
                isDisabled={isOptimizing}
              >
                {isOptimizing ? 'Optimizing...' : 'Run Optimization'}
              </Button>
            </VStack>
          </CardBody>
        </Card>

        {/* Results */}
        {result && (
          <>
            {/* Chip Recommendations */}
            {result.all_chip_recommendations && result.all_chip_recommendations.length > 0 && (
              <Card bg={cardBg} borderColor={borderColor}>
                <CardHeader>
                  <HStack>
                    <Icon as={FiZap} boxSize={5} color="yellow.500" />
                    <Heading size="md">Chip Strategy</Heading>
                  </HStack>
                </CardHeader>
                <CardBody>
                  {result.chip_recommendation && (
                    <Alert 
                      status="success" 
                      borderRadius="md" 
                      mb={4}
                      colorScheme={CHIP_COLORS[result.chip_recommendation.chip]}
                    >
                      <AlertIcon />
                      <Box>
                        <AlertTitle>
                          Recommended: Use {CHIP_LABELS[result.chip_recommendation.chip]} this week!
                        </AlertTitle>
                        <AlertDescription>
                          {result.chip_recommendation.reason}
                          {' '}(+{result.chip_recommendation.expected_points_gain.toFixed(1)} expected pts)
                        </AlertDescription>
                      </Box>
                    </Alert>
                  )}

                  <Text fontSize="sm" color="gray.500" mb={3}>
                    Upcoming chip opportunities:
                  </Text>

                  <Flex gap={4} wrap="wrap">
                    {result.all_chip_recommendations.slice(0, 4).map((rec, idx) => (
                      <Box key={idx} flex="1" minW="200px">
                        <ChipRecommendationCard rec={rec} />
                      </Box>
                    ))}
                  </Flex>
                </CardBody>
              </Card>
            )}

            {/* Squad View */}
            <Card bg={cardBg} borderColor={borderColor}>
              <CardHeader>
                <HStack justify="space-between">
                  <HStack>
                    <Icon as={FiStar} boxSize={5} color="yellow.500" />
                    <Heading size="md">Recommended Squad</Heading>
                  </HStack>
                  <HStack>
                    <Badge colorScheme="green" fontSize="md" px={3} py={1}>
                      {result.meta.objective_value.toFixed(1)} xPts
                    </Badge>
                    <Badge colorScheme="blue" fontSize="md" px={3} py={1}>
                      {result.result.total_value.toFixed(1)}m
                    </Badge>
                  </HStack>
                </HStack>
              </CardHeader>
              <CardBody>
                <SquadView squad={result.result} />
              </CardBody>
            </Card>

            {/* Transfer Plan */}
            {result.transfer_plan && result.transfer_plan.transfer_count > 0 && (
              <Card bg={cardBg} borderColor={borderColor}>
                <CardHeader>
                  <HStack justify="space-between">
                    <HStack>
                      <Icon as={FiTrendingUp} boxSize={5} color="blue.500" />
                      <Heading size="md">Transfer Plan</Heading>
                    </HStack>
                    <HStack>
                      <Badge colorScheme={result.transfer_plan.hits_taken > 0 ? 'red' : 'green'}>
                        {result.transfer_plan.hits_taken > 0 
                          ? `${result.transfer_plan.hits_taken} hit(s) (-${result.transfer_plan.points_cost} pts)`
                          : 'No hits required'
                        }
                      </Badge>
                    </HStack>
                  </HStack>
                </CardHeader>
                <CardBody>
                  <VStack spacing={4} align="stretch">
                    <HStack justify="space-around" wrap="wrap" spacing={8}>
                      <VStack>
                        <Text fontWeight="bold" color="red.500">OUT</Text>
                        {result.transfer_plan.players_out.map((p) => (
                          <HStack key={p.player_id}>
                            <Badge colorScheme="gray">{p.position}</Badge>
                            <Text>{p.name}</Text>
                            <Text color="gray.500">{p.price}m</Text>
                          </HStack>
                        ))}
                      </VStack>

                      <Icon as={FiArrowRight} boxSize={8} color="gray.400" />

                      <VStack>
                        <Text fontWeight="bold" color="green.500">IN</Text>
                        {result.transfer_plan.players_in.map((p) => (
                          <HStack key={p.player_id}>
                            <Badge colorScheme="gray">{p.position}</Badge>
                            <Text>{p.name}</Text>
                            <Text color="gray.500">{p.price}m</Text>
                          </HStack>
                        ))}
                      </VStack>
                    </HStack>

                    <Divider />

                    {/* Apply Flow - Show buttons directly */}
                    <HStack justify="center" spacing={4} flexWrap="wrap">
                      <Button
                        colorScheme="blue"
                        leftIcon={<Icon as={FiInfo} />}
                        onClick={() => window.open('https://fantasy.premierleague.com/transfers', '_blank')}
                      >
                        Open FPL Transfers Page
                      </Button>
                      {isConnected && (
                        <Button
                          colorScheme="green"
                          leftIcon={<Icon as={FiCheck} />}
                          onClick={onOpen}
                        >
                          Try Auto-Apply
                        </Button>
                      )}
                    </HStack>

                    {/* Manual Transfer Instructions */}
                    <Alert status="info" borderRadius="md" mt={4}>
                      <AlertIcon />
                      <Box>
                        <AlertTitle>How to Apply These Transfers</AlertTitle>
                        <AlertDescription>
                          <Text fontSize="sm" mb={2}>
                            Due to FPL's security measures, automatic transfers may not work. 
                            Use the transfer details above to manually make changes:
                          </Text>
                          <Text fontSize="sm" fontWeight="bold">
                            1. Click "Open FPL Transfers Page" above
                          </Text>
                          <Text fontSize="sm">
                            2. Transfer OUT: {result.transfer_plan.players_out.map(p => p.name).join(', ')}
                          </Text>
                          <Text fontSize="sm">
                            3. Transfer IN: {result.transfer_plan.players_in.map(p => p.name).join(', ')}
                          </Text>
                        </AlertDescription>
                      </Box>
                    </Alert>
                  </VStack>
                </CardBody>
              </Card>
            )}

            {/* No transfers needed */}
            {result.transfer_plan && result.transfer_plan.transfer_count === 0 && (
              <Alert status="success" borderRadius="md">
                <AlertIcon />
                <Box>
                  <AlertTitle>No Transfers Needed</AlertTitle>
                  <AlertDescription>
                    Your current team is already optimal based on the settings!
                  </AlertDescription>
                </Box>
              </Alert>
            )}
          </>
        )}

        {/* Confirmation Modal */}
        <Modal isOpen={isOpen} onClose={onClose} isCentered size="lg">
          <ModalOverlay />
          <ModalContent>
            <ModalHeader>Confirm Transfers</ModalHeader>
            <ModalCloseButton />
            <ModalBody>
              {result?.transfer_plan && (
                <VStack spacing={4} align="stretch">
                  <Alert status={result.transfer_plan.hits_taken > 0 ? 'warning' : 'success'}>
                    <AlertIcon />
                    <Box>
                      <Text fontWeight="bold">
                        {result.transfer_plan.transfer_count} transfer(s) will be made
                      </Text>
                      {result.transfer_plan.hits_taken > 0 && (
                        <Text color="red.500">
                          Point hit: -{result.transfer_plan.points_cost} points
                        </Text>
                      )}
                    </Box>
                  </Alert>

                  <Box>
                    <Text fontWeight="bold" mb={2}>Transfers:</Text>
                    <List spacing={2}>
                      {result.transfer_plan.players_out.map((out, idx) => {
                        const inPlayer = result.transfer_plan!.players_in[idx]
                        return (
                          <ListItem key={out.player_id}>
                            <HStack>
                              <ListIcon as={FiArrowRight} color="green.500" />
                              <Text color="red.500">{out.name}</Text>
                              <Icon as={FiArrowRight} />
                              <Text color="green.500">{inPlayer?.name || 'Unknown'}</Text>
                            </HStack>
                          </ListItem>
                        )
                      })}
                    </List>
                  </Box>

                  <Alert status="info">
                    <AlertIcon />
                    <Box>
                      <Text fontSize="sm">
                        Choose "Apply to FPL" to automatically make these transfers, or "Open FPL" to apply manually.
                      </Text>
                    </Box>
                  </Alert>
                </VStack>
              )}
            </ModalBody>
            <ModalFooter>
              <HStack spacing={2}>
                <Button 
                  variant="ghost" 
                  onClick={onClose}
                >
                  Cancel
                </Button>
                <Button
                  variant="outline"
                  colorScheme="blue"
                  leftIcon={<Icon as={FiExternalLink} />}
                  onClick={() => {
                    window.open('https://fantasy.premierleague.com/transfers', '_blank')
                    toast({
                      title: 'FPL Transfers Page Opened',
                      description: 'Apply the transfers shown above on the FPL website.',
                      status: 'info',
                      duration: 5000,
                    })
                  }}
                >
                  Open FPL
                </Button>
                <Button
                  colorScheme="green"
                  leftIcon={isApplying ? <Spinner size="sm" /> : <Icon as={FiCheck} />}
                  isDisabled={isApplying}
                  onClick={async () => {
                    if (!result?.transfer_plan) return
                    
                    setIsApplying(true)
                    try {
                      const transfersIn = result.transfer_plan.players_in.map(p => p.player_id)
                      const transfersOut = result.transfer_plan.players_out.map(p => p.player_id)
                      
                      const response = await api.applyTransfersWithCookies(
                        transfersIn,
                        transfersOut,
                        false, // wildcard
                        false  // freehit
                      )
                      
                      if (response.success) {
                        toast({
                          title: 'Transfers Applied!',
                          description: response.message,
                          status: 'success',
                          duration: 5000,
                        })
                        onClose()
                      } else {
                        throw new Error(response.message)
                      }
                    } catch (error: any) {
                      console.error('Apply transfers error:', error)
                      let errorMsg = error?.response?.data?.detail || error?.message || 'Failed to apply transfers'
                      let errorTitle = 'Transfer Failed'
                      
                      // Check for specific FPL errors
                      if (errorMsg.includes('not open for transfers') || errorMsg.includes('cannot_transfer')) {
                        errorTitle = 'Transfer Window Closed'
                        errorMsg = 'The FPL transfer window is currently closed. This happens during matches or after the gameweek deadline. Please try again when the window opens.'
                      } else if (errorMsg.includes('authentication') || errorMsg.includes('session')) {
                        errorTitle = 'Session Expired'
                        errorMsg = 'Your session has expired. Please refresh your cookies in Settings.'
                      }
                      
                      toast({
                        title: errorTitle,
                        description: errorMsg,
                        status: 'warning',
                        duration: 10000,
                        isClosable: true,
                      })
                    } finally {
                      setIsApplying(false)
                    }
                  }}
                >
                  {isApplying ? 'Applying...' : 'Apply to FPL'}
                </Button>
              </HStack>
            </ModalFooter>
          </ModalContent>
        </Modal>
      </VStack>
    </Box>
  )
}
