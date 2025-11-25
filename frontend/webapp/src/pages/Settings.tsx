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
  FormHelperText,
  Input,
  Button,
  NumberInput,
  NumberInputField,
  NumberInputStepper,
  NumberIncrementStepper,
  NumberDecrementStepper,
  Switch,
  useColorModeValue,
  useToast,
  Alert,
  AlertIcon,
  AlertTitle,
  AlertDescription,
  Badge,
  Divider,
  Icon,
  InputGroup,
  InputRightElement,
  IconButton,
  Spinner,
} from '@chakra-ui/react'
import { 
  FiUser, 
  FiSettings, 
  FiClock, 
  FiShield,
  FiEye,
  FiEyeOff,
  FiCheck,
  FiX,
  FiLogOut,
} from 'react-icons/fi'
import api, { ScheduleConfig, AccountStatus } from '../api/client'

// Session token storage key
const SESSION_TOKEN_KEY = 'fpl_session_token'

export default function Settings() {
  const cardBg = useColorModeValue('white', 'gray.800')
  const borderColor = useColorModeValue('gray.200', 'gray.700')
  const toast = useToast()

  // FPL Account Configuration
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [teamId, setTeamId] = useState<number | ''>('')
  const [showPassword, setShowPassword] = useState(false)
  const [isConnecting, setIsConnecting] = useState(false)
  const [accountStatus, setAccountStatus] = useState<AccountStatus | null>(null)
  const [sessionToken, setSessionToken] = useState<string | null>(null)

  // Scheduler Configuration
  const [schedulerEnabled, setSchedulerEnabled] = useState(false)
  const [hoursBeforeDeadline, setHoursBeforeDeadline] = useState(2)
  const [autoApply, setAutoApply] = useState(false)
  const [maxHits, setMaxHits] = useState(4)
  const [isSavingScheduler, setIsSavingScheduler] = useState(false)

  // Default Optimization Settings
  const [defaultBudget, setDefaultBudget] = useState(100.0)
  const [defaultHorizon, setDefaultHorizon] = useState(6)
  const [defaultDiscount, setDefaultDiscount] = useState(0.92)

  // Load saved settings on mount
  useEffect(() => {
    const savedToken = localStorage.getItem(SESSION_TOKEN_KEY)
    if (savedToken) {
      setSessionToken(savedToken)
      checkAccountStatus(savedToken)
    }

    // Load default optimization settings
    const savedBudget = localStorage.getItem('fpl_default_budget')
    const savedHorizon = localStorage.getItem('fpl_default_horizon')
    const savedDiscount = localStorage.getItem('fpl_default_discount')
    
    if (savedBudget) setDefaultBudget(parseFloat(savedBudget))
    if (savedHorizon) setDefaultHorizon(parseInt(savedHorizon))
    if (savedDiscount) setDefaultDiscount(parseFloat(savedDiscount))
  }, [])

  const checkAccountStatus = async (token: string) => {
    try {
      const status = await api.getAccountStatus(token)
      setAccountStatus(status)
    } catch (error) {
      console.error('Failed to check account status:', error)
      setAccountStatus(null)
    }
  }

  const handleConnect = async () => {
    if (!email || !password || !teamId) {
      toast({
        title: 'Missing fields',
        description: 'Please fill in all fields',
        status: 'warning',
        duration: 3000,
      })
      return
    }

    setIsConnecting(true)
    try {
      const response = await api.configureAccount({
        email,
        password,
        team_id: Number(teamId),
      })

      // Save session token
      localStorage.setItem(SESSION_TOKEN_KEY, response.session_token)
      setSessionToken(response.session_token)

      // Check status
      await checkAccountStatus(response.session_token)

      // Clear sensitive fields
      setPassword('')

      toast({
        title: 'Account Connected',
        description: response.message,
        status: 'success',
        duration: 5000,
      })
    } catch (error) {
      toast({
        title: 'Connection Failed',
        description: 'Failed to connect to FPL account. Please check your credentials.',
        status: 'error',
        duration: 5000,
      })
    } finally {
      setIsConnecting(false)
    }
  }

  const handleDisconnect = async () => {
    if (!sessionToken) return

    try {
      await api.logout(sessionToken)
    } catch (error) {
      console.error('Logout error:', error)
    }

    // Clear local state regardless of API response
    localStorage.removeItem(SESSION_TOKEN_KEY)
    setSessionToken(null)
    setAccountStatus(null)
    setEmail('')
    setTeamId('')

    toast({
      title: 'Disconnected',
      description: 'FPL account disconnected',
      status: 'info',
      duration: 3000,
    })
  }

  const handleSaveScheduler = async () => {
    setIsSavingScheduler(true)
    try {
      const config: ScheduleConfig = {
        enabled: schedulerEnabled,
        hours_before_deadline: hoursBeforeDeadline,
        auto_apply: autoApply,
        max_hits: maxHits,
      }

      await api.configureScheduler(config, sessionToken || undefined)

      toast({
        title: 'Scheduler Updated',
        description: schedulerEnabled 
          ? `Will run ${hoursBeforeDeadline} hours before each deadline`
          : 'Scheduler disabled',
        status: 'success',
        duration: 3000,
      })
    } catch (error) {
      toast({
        title: 'Failed to update scheduler',
        status: 'error',
        duration: 3000,
      })
    } finally {
      setIsSavingScheduler(false)
    }
  }

  const handleSaveDefaults = () => {
    localStorage.setItem('fpl_default_budget', defaultBudget.toString())
    localStorage.setItem('fpl_default_horizon', defaultHorizon.toString())
    localStorage.setItem('fpl_default_discount', defaultDiscount.toString())

    toast({
      title: 'Settings Saved',
      description: 'Default optimization settings updated',
      status: 'success',
      duration: 3000,
    })
  }

  return (
    <Box>
      <VStack spacing={6} align="stretch">
        <Box>
          <Heading size="lg" mb={2}>Settings</Heading>
          <Text color="gray.500">
            Configure your FPL account and optimization preferences
          </Text>
        </Box>

        {/* FPL Account Connection */}
        <Card bg={cardBg} borderColor={borderColor}>
          <CardHeader>
            <HStack>
              <Icon as={FiUser} boxSize={5} color="green.500" />
              <Heading size="md">FPL Account</Heading>
              {accountStatus?.configured && (
                <Badge colorScheme="green" ml="auto">Connected</Badge>
              )}
            </HStack>
          </CardHeader>
          <CardBody>
            {accountStatus?.configured ? (
              <VStack spacing={4} align="stretch">
                <Alert status="success" borderRadius="md">
                  <AlertIcon />
                  <Box>
                    <AlertTitle>Account Connected</AlertTitle>
                    <AlertDescription>
                      Team ID: {accountStatus.team_id}
                      {accountStatus.authenticated && ' (Authenticated)'}
                    </AlertDescription>
                  </Box>
                </Alert>
                
                <HStack justify="space-between">
                  <Text>Your current team will be used for optimization</Text>
                  <Button
                    leftIcon={<Icon as={FiLogOut} />}
                    colorScheme="red"
                    variant="outline"
                    size="sm"
                    onClick={handleDisconnect}
                  >
                    Disconnect
                  </Button>
                </HStack>
              </VStack>
            ) : (
              <VStack spacing={4} align="stretch">
                <Alert status="info" borderRadius="md">
                  <AlertIcon />
                  <Box>
                    <AlertTitle>Connect Your FPL Account</AlertTitle>
                    <AlertDescription>
                      Enter your FPL credentials to enable personalized optimization 
                      and automatic transfers
                    </AlertDescription>
                  </Box>
                </Alert>

                <FormControl>
                  <FormLabel>FPL Email</FormLabel>
                  <Input
                    type="email"
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    placeholder="your-email@example.com"
                  />
                </FormControl>

                <FormControl>
                  <FormLabel>FPL Password</FormLabel>
                  <InputGroup>
                    <Input
                      type={showPassword ? 'text' : 'password'}
                      value={password}
                      onChange={(e) => setPassword(e.target.value)}
                      placeholder="Your FPL password"
                    />
                    <InputRightElement>
                      <IconButton
                        aria-label={showPassword ? 'Hide password' : 'Show password'}
                        icon={<Icon as={showPassword ? FiEyeOff : FiEye} />}
                        variant="ghost"
                        size="sm"
                        onClick={() => setShowPassword(!showPassword)}
                      />
                    </InputRightElement>
                  </InputGroup>
                  <FormHelperText>
                    Your credentials are only stored locally and used to authenticate with the official FPL API
                  </FormHelperText>
                </FormControl>

                <FormControl>
                  <FormLabel>Team ID</FormLabel>
                  <NumberInput
                    value={teamId}
                    onChange={(_, val) => setTeamId(val || '')}
                    min={1}
                  >
                    <NumberInputField placeholder="e.g. 1234567" />
                  </NumberInput>
                  <FormHelperText>
                    Find this in your FPL URL: fantasy.premierleague.com/entry/[TEAM_ID]/
                  </FormHelperText>
                </FormControl>

                <Button
                  colorScheme="green"
                  leftIcon={isConnecting ? <Spinner size="sm" /> : <Icon as={FiCheck} />}
                  onClick={handleConnect}
                  isDisabled={isConnecting || !email || !password || !teamId}
                >
                  {isConnecting ? 'Connecting...' : 'Connect Account'}
                </Button>
              </VStack>
            )}
          </CardBody>
        </Card>

        {/* Scheduler Configuration */}
        <Card bg={cardBg} borderColor={borderColor}>
          <CardHeader>
            <HStack>
              <Icon as={FiClock} boxSize={5} color="blue.500" />
              <Heading size="md">Automatic Optimization</Heading>
              {schedulerEnabled && (
                <Badge colorScheme="blue" ml="auto">Enabled</Badge>
              )}
            </HStack>
          </CardHeader>
          <CardBody>
            <VStack spacing={4} align="stretch">
              <FormControl display="flex" alignItems="center">
                <FormLabel mb={0}>Enable automatic optimization</FormLabel>
                <Switch
                  isChecked={schedulerEnabled}
                  onChange={(e) => setSchedulerEnabled(e.target.checked)}
                  colorScheme="green"
                />
              </FormControl>

              {schedulerEnabled && (
                <>
                  <FormControl>
                    <FormLabel>Run optimization before deadline</FormLabel>
                    <NumberInput
                      value={hoursBeforeDeadline}
                      onChange={(_, val) => setHoursBeforeDeadline(val || 2)}
                      min={0.5}
                      max={48}
                      step={0.5}
                    >
                      <NumberInputField />
                      <NumberInputStepper>
                        <NumberIncrementStepper />
                        <NumberDecrementStepper />
                      </NumberInputStepper>
                    </NumberInput>
                    <FormHelperText>Hours before each gameweek deadline</FormHelperText>
                  </FormControl>

                  <Divider />

                  <FormControl display="flex" alignItems="center">
                    <FormLabel mb={0}>
                      Auto-apply recommended transfers
                    </FormLabel>
                    <Switch
                      isChecked={autoApply}
                      onChange={(e) => setAutoApply(e.target.checked)}
                      colorScheme="orange"
                    />
                  </FormControl>

                  {autoApply && (
                    <>
                      <Alert status="warning" borderRadius="md">
                        <AlertIcon />
                        <Text fontSize="sm">
                          Transfers will be automatically applied to your FPL team. 
                          Use with caution!
                        </Text>
                      </Alert>

                      <FormControl>
                        <FormLabel>Maximum hits to auto-apply</FormLabel>
                        <NumberInput
                          value={maxHits}
                          onChange={(_, val) => setMaxHits(val || 0)}
                          min={0}
                          max={16}
                        >
                          <NumberInputField />
                          <NumberInputStepper>
                            <NumberIncrementStepper />
                            <NumberDecrementStepper />
                          </NumberInputStepper>
                        </NumberInput>
                        <FormHelperText>
                          Transfers requiring more hits than this will not be auto-applied
                        </FormHelperText>
                      </FormControl>
                    </>
                  )}
                </>
              )}

              <Button
                colorScheme="blue"
                onClick={handleSaveScheduler}
                isLoading={isSavingScheduler}
                isDisabled={!accountStatus?.configured}
              >
                Save Scheduler Settings
              </Button>

              {!accountStatus?.configured && (
                <Text fontSize="sm" color="gray.500">
                  Connect your FPL account first to enable automatic optimization
                </Text>
              )}
            </VStack>
          </CardBody>
        </Card>

        {/* Default Optimization Settings */}
        <Card bg={cardBg} borderColor={borderColor}>
          <CardHeader>
            <HStack>
              <Icon as={FiSettings} boxSize={5} color="purple.500" />
              <Heading size="md">Default Optimization Settings</Heading>
            </HStack>
          </CardHeader>
          <CardBody>
            <VStack spacing={4} align="stretch">
              <FormControl>
                <FormLabel>Default Budget (millions)</FormLabel>
                <NumberInput
                  value={defaultBudget}
                  onChange={(_, val) => setDefaultBudget(val || 100)}
                  min={50}
                  max={120}
                  step={0.5}
                  precision={1}
                >
                  <NumberInputField />
                  <NumberInputStepper>
                    <NumberIncrementStepper />
                    <NumberDecrementStepper />
                  </NumberInputStepper>
                </NumberInput>
              </FormControl>

              <FormControl>
                <FormLabel>Default Horizon (gameweeks)</FormLabel>
                <NumberInput
                  value={defaultHorizon}
                  onChange={(_, val) => setDefaultHorizon(val || 6)}
                  min={1}
                  max={10}
                >
                  <NumberInputField />
                  <NumberInputStepper>
                    <NumberIncrementStepper />
                    <NumberDecrementStepper />
                  </NumberInputStepper>
                </NumberInput>
                <FormHelperText>
                  Number of gameweeks to optimize for
                </FormHelperText>
              </FormControl>

              <FormControl>
                <FormLabel>Discount Factor</FormLabel>
                <NumberInput
                  value={defaultDiscount}
                  onChange={(_, val) => setDefaultDiscount(val || 0.92)}
                  min={0.5}
                  max={1.0}
                  step={0.01}
                  precision={2}
                >
                  <NumberInputField />
                  <NumberInputStepper>
                    <NumberIncrementStepper />
                    <NumberDecrementStepper />
                  </NumberInputStepper>
                </NumberInput>
                <FormHelperText>
                  How much to discount future gameweek points (0.92 = 8% per week)
                </FormHelperText>
              </FormControl>

              <Button colorScheme="purple" onClick={handleSaveDefaults}>
                Save Defaults
              </Button>
            </VStack>
          </CardBody>
        </Card>

        {/* Security Notice */}
        <Card bg={cardBg} borderColor={borderColor}>
          <CardHeader>
            <HStack>
              <Icon as={FiShield} boxSize={5} color="green.500" />
              <Heading size="md">Security & Privacy</Heading>
            </HStack>
          </CardHeader>
          <CardBody>
            <VStack spacing={3} align="stretch">
              <HStack>
                <Icon as={FiCheck} color="green.500" />
                <Text fontSize="sm">Credentials are stored locally in your browser</Text>
              </HStack>
              <HStack>
                <Icon as={FiCheck} color="green.500" />
                <Text fontSize="sm">Authentication happens directly with the official FPL API</Text>
              </HStack>
              <HStack>
                <Icon as={FiCheck} color="green.500" />
                <Text fontSize="sm">Transfers require explicit confirmation (unless auto-apply is enabled)</Text>
              </HStack>
              <HStack>
                <Icon as={FiX} color="red.500" />
                <Text fontSize="sm">Credentials are never sent to any third-party servers</Text>
              </HStack>
            </VStack>
          </CardBody>
        </Card>
      </VStack>
    </Box>
  )
}
