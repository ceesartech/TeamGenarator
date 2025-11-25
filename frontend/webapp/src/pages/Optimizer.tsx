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
} from '@chakra-ui/react'
import { 
  FiPlay, 
  FiCheck, 
  FiTrendingUp,
  FiTarget,
  FiStar,
  FiZap,
  FiInfo,
} from 'react-icons/fi'
import { useMetadata, useApplyPlan } from '../hooks/useApi'
import api, { 
  SmartOptimizeRequest, 
  SmartOptimizeResponse, 
  ChipRecommendation,
  ChipType,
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

export default function Optimizer() {
  const cardBg = useColorModeValue('white', 'gray.800')
  const borderColor = useColorModeValue('gray.200', 'gray.700')
  const toast = useToast()
  const { isOpen, onOpen, onClose } = useDisclosure()

  const { data: metadata } = useMetadata()
  const applyMutation = useApplyPlan()

  // Form state
  const [budget, setBudget] = useState(100.0)
  const [horizon, setHorizon] = useState(6)
  const [discount, setDiscount] = useState(0.92)
  const [freeTransfers, setFreeTransfers] = useState(1)
  const [forceNames, setForceNames] = useState<string[]>([])
  const [nameInput, setNameInput] = useState('')
  const considerChips = true

  // Optimization state
  const [isOptimizing, setIsOptimizing] = useState(false)
  const [result, setResult] = useState<SmartOptimizeResponse | null>(null)
  const [sessionToken, setSessionToken] = useState<string | null>(null)

  // Load session token and defaults
  useEffect(() => {
    const token = localStorage.getItem(SESSION_TOKEN_KEY)
    if (token) setSessionToken(token)

    const savedBudget = localStorage.getItem('fpl_default_budget')
    const savedHorizon = localStorage.getItem('fpl_default_horizon')
    const savedDiscount = localStorage.getItem('fpl_default_discount')

    if (savedBudget) setBudget(parseFloat(savedBudget))
    if (savedHorizon) setHorizon(parseInt(savedHorizon))
    if (savedDiscount) setDiscount(parseFloat(savedDiscount))
  }, [])

  const handleAddName = () => {
    if (nameInput.trim() && !forceNames.includes(nameInput.trim())) {
      setForceNames([...forceNames, nameInput.trim()])
      setNameInput('')
    }
  }

  const handleRemoveName = (name: string) => {
    setForceNames(forceNames.filter((n) => n !== name))
  }

  const handleOptimize = async () => {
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
        budget,
        horizon,
        discount,
        free_transfers: freeTransfers,
        transfer_cost: 4,
        must_include_ids: [],
        must_exclude_ids: [],
        force_names: forceNames.length > 0 ? forceNames : undefined,
        consider_chips: considerChips,
      }

      const response = await api.optimizeSmart(request, sessionToken || undefined)
      setResult(response)

      toast({
        title: 'Optimization Complete',
        description: `Found squad with ${response.meta.objective_value.toFixed(1)} expected points`,
        status: 'success',
        duration: 5000,
      })
    } catch (error) {
      toast({
        title: 'Optimization Failed',
        description: 'An error occurred during optimization',
        status: 'error',
        duration: 5000,
      })
    } finally {
      setIsOptimizing(false)
    }
  }

  const handleApplyPlan = async (dryRun: boolean) => {
    if (!result?.transfer_plan) return

    try {
      const response = await api.applyPlan(
        result.transfer_plan,
        dryRun,
        !dryRun // confirm_hits when not dry run
      )

      if (dryRun) {
        toast({
          title: 'Dry Run Complete',
          description: response.message,
          status: 'info',
          duration: 5000,
        })
      } else {
        toast({
          title: 'Transfers Applied',
          description: response.message,
          status: 'success',
          duration: 5000,
        })
        onClose()
      }
    } catch (error) {
      toast({
        title: 'Transfer Failed',
        description: 'Failed to apply transfers',
        status: 'error',
        duration: 5000,
      })
    }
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
        {!sessionToken && (
          <Alert status="info" borderRadius="md">
            <AlertIcon />
            <Box>
              <AlertTitle>Connect Your FPL Account</AlertTitle>
              <AlertDescription>
                Go to Settings to connect your FPL account for personalized optimization
              </AlertDescription>
            </Box>
          </Alert>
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
                          : 'No hits'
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

                      <Icon as={FiTrendingUp} boxSize={8} color="gray.400" />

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

                    <HStack justify="center" spacing={4}>
                      <Button
                        leftIcon={<Icon as={FiInfo} />}
                        variant="outline"
                        onClick={() => handleApplyPlan(true)}
                      >
                        Preview (Dry Run)
                      </Button>
                      <Button
                        colorScheme="green"
                        leftIcon={<Icon as={FiCheck} />}
                        onClick={onOpen}
                        isDisabled={!sessionToken}
                      >
                        Apply Transfers
                      </Button>
                    </HStack>

                    {!sessionToken && (
                      <Text fontSize="sm" color="gray.500" textAlign="center">
                        Connect your FPL account in Settings to apply transfers
                      </Text>
                    )}
                  </VStack>
                </CardBody>
              </Card>
            )}
          </>
        )}

        {/* Confirmation Modal */}
        <Modal isOpen={isOpen} onClose={onClose} isCentered>
          <ModalOverlay />
          <ModalContent>
            <ModalHeader>Confirm Transfers</ModalHeader>
            <ModalCloseButton />
            <ModalBody>
              {result?.transfer_plan && (
                <VStack spacing={4} align="stretch">
                  <Alert status={result.transfer_plan.hits_taken > 0 ? 'warning' : 'info'}>
                    <AlertIcon />
                    <Box>
                      <Text fontWeight="bold">
                        {result.transfer_plan.transfer_count} transfer(s)
                      </Text>
                      {result.transfer_plan.hits_taken > 0 && (
                        <Text>
                          This will cost {result.transfer_plan.points_cost} points
                        </Text>
                      )}
                    </Box>
                  </Alert>

                  <Text>
                    Are you sure you want to apply these transfers to your FPL team?
                    This action cannot be undone.
                  </Text>
                </VStack>
              )}
            </ModalBody>
            <ModalFooter>
              <Button variant="ghost" mr={3} onClick={onClose}>
                Cancel
              </Button>
              <Button
                colorScheme="green"
                leftIcon={<Icon as={FiCheck} />}
                onClick={() => handleApplyPlan(false)}
                isLoading={applyMutation.isPending}
              >
                Confirm & Apply
              </Button>
            </ModalFooter>
          </ModalContent>
        </Modal>
      </VStack>
    </Box>
  )
}
