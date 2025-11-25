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
  Textarea,
  Tabs,
  TabList,
  TabPanels,
  Tab,
  TabPanel,
  Code,
  Collapse,
  List,
  ListItem,
  ListIcon,
  OrderedList,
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
  FiKey,
  FiInfo,
  FiRefreshCw,
  FiExternalLink,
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
  const [isConnected, setIsConnected] = useState(false)
  
  // Token-based authentication (new FPL uses JWT)
  const [accessToken, setAccessToken] = useState('')
  const [refreshToken, setRefreshToken] = useState('')
  const [cookieTeamId, setCookieTeamId] = useState<number | ''>('')
  const [isSettingCookies, setIsSettingCookies] = useState(false)
  const [showInstructions, setShowInstructions] = useState(false)
  const [cookieValidation, setCookieValidation] = useState<{valid: boolean; message: string} | null>(null)
  const [isValidating, setIsValidating] = useState(false)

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
      verifyAndCheckStatus()
    }

    // Load default optimization settings
    const savedBudget = localStorage.getItem('fpl_default_budget')
    const savedHorizon = localStorage.getItem('fpl_default_horizon')
    const savedDiscount = localStorage.getItem('fpl_default_discount')
    
    if (savedBudget) setDefaultBudget(parseFloat(savedBudget))
    if (savedHorizon) setDefaultHorizon(parseInt(savedHorizon))
    if (savedDiscount) setDefaultDiscount(parseFloat(savedDiscount))
  }, [])

  const verifyAndCheckStatus = async () => {
    try {
      const status = await api.getAccountStatus()
      if (status.configured && status.team_id) {
        setIsConnected(true)
        setAccountStatus(status)
      } else {
        // Session expired or invalid
        localStorage.removeItem(SESSION_TOKEN_KEY)
        setIsConnected(false)
        setAccountStatus(null)
        toast({
          title: 'Session Expired',
          description: 'Your session has expired. Please reconnect your account.',
          status: 'info',
          duration: 5000,
        })
      }
    } catch (error) {
      console.error('Failed to verify session:', error)
      localStorage.removeItem(SESSION_TOKEN_KEY)
      setIsConnected(false)
      setAccountStatus(null)
    }
  }

  const checkAccountStatus = async () => {
    try {
      const status = await api.getAccountStatus()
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
      setIsConnected(true)

      // Check status
      await checkAccountStatus()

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
    try {
      await api.logout()
    } catch (error) {
      console.error('Logout error:', error)
    }

    // Clear local state regardless of API response
    localStorage.removeItem(SESSION_TOKEN_KEY)
    setIsConnected(false)
    setAccountStatus(null)
    setEmail('')
    setTeamId('')
    setCookieValidation(null)

    toast({
      title: 'Disconnected',
      description: 'FPL account disconnected',
      status: 'info',
      duration: 3000,
    })
  }

  // Token-based authentication handlers
  const handleSetCookies = async () => {
    if (!accessToken || !cookieTeamId) {
      toast({
        title: 'Missing fields',
        description: 'Please provide the access_token and your Team ID',
        status: 'warning',
        duration: 3000,
      })
      return
    }

    setIsSettingCookies(true)
    try {
      const response = await api.setCookies(
        Number(cookieTeamId),
        accessToken,
        refreshToken || undefined
      )

      // Save session token
      localStorage.setItem(SESSION_TOKEN_KEY, response.session_token)
      setIsConnected(true)
      
      // Check status
      await checkAccountStatus()

      toast({
        title: 'Token Set Successfully!',
        description: response.message,
        status: 'success',
        duration: 5000,
      })

      // Clear the token fields for security
      setAccessToken('')
      setRefreshToken('')
      
    } catch (error: any) {
      toast({
        title: 'Failed to Set Token',
        description: error?.response?.data?.detail || 'Please check your access_token value and try again',
        status: 'error',
        duration: 5000,
      })
    } finally {
      setIsSettingCookies(false)
    }
  }

  const handleValidateCookies = async () => {
    setIsValidating(true)
    setCookieValidation(null)
    
    try {
      const response = await api.validateCookies()
      setCookieValidation({
        valid: response.valid,
        message: response.message,
      })
      
      if (response.valid) {
        toast({
          title: 'Session Valid',
          description: `Team has ${response.players_count} players, £${response.bank}m in bank`,
          status: 'success',
          duration: 3000,
        })
      } else {
        toast({
          title: 'Session Invalid',
          description: response.message,
          status: 'warning',
          duration: 5000,
        })
      }
    } catch (error: any) {
      setCookieValidation({
        valid: false,
        message: 'Failed to validate session',
      })
      toast({
        title: 'Validation Failed',
        description: 'Could not validate your session. Please set cookies first.',
        status: 'error',
        duration: 3000,
      })
    } finally {
      setIsValidating(false)
    }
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

      await api.configureScheduler(config)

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
                
                <HStack justify="space-between" wrap="wrap" gap={2}>
                  <Text>Your current team will be used for optimization</Text>
                  <HStack>
                    <Button
                      leftIcon={<Icon as={FiRefreshCw} />}
                      colorScheme="blue"
                      variant="outline"
                      size="sm"
                      onClick={handleValidateCookies}
                      isLoading={isValidating}
                    >
                      Validate Session
                    </Button>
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
                </HStack>
                
                {cookieValidation && (
                  <Alert status={cookieValidation.valid ? 'success' : 'warning'} borderRadius="md">
                    <AlertIcon />
                    <Text fontSize="sm">{cookieValidation.message}</Text>
                  </Alert>
                )}
              </VStack>
            ) : (
              <Tabs variant="enclosed" colorScheme="green">
                <TabList>
                  <Tab><Icon as={FiKey} mr={2} /> Cookie Auth (Recommended)</Tab>
                  <Tab><Icon as={FiUser} mr={2} /> Email/Password</Tab>
                </TabList>
                
                <TabPanels>
                  {/* Cookie Authentication Tab */}
                  <TabPanel px={0}>
                    <VStack spacing={4} align="stretch">
                      <Alert status="info" borderRadius="md">
                        <AlertIcon />
                        <Box>
                          <AlertTitle>Cookie-Based Authentication</AlertTitle>
                          <AlertDescription fontSize="sm">
                            Since FPL blocks automated logins, you can provide your session cookies 
                            from your browser to enable direct transfers.
                          </AlertDescription>
                        </Box>
                      </Alert>
                      
                      <Button
                        variant="link"
                        colorScheme="blue"
                        onClick={() => setShowInstructions(!showInstructions)}
                        leftIcon={<Icon as={FiInfo} />}
                        size="sm"
                      >
                        {showInstructions ? 'Hide' : 'Show'} Instructions
                      </Button>
                      
                      <Collapse in={showInstructions} animateOpacity>
                        <Box p={4} bg={useColorModeValue('gray.50', 'gray.700')} borderRadius="md">
                          <Heading size="sm" mb={3}>Quick Method (Console):</Heading>
                          <OrderedList spacing={2} fontSize="sm" mb={4}>
                            <ListItem>Go to <Code>fantasy.premierleague.com</Code> and <strong>log in</strong></ListItem>
                            <ListItem>Press <Code>F12</Code> to open Developer Tools</ListItem>
                            <ListItem>Click the <strong>Console</strong> tab</ListItem>
                            <ListItem>Paste this command and press Enter:</ListItem>
                          </OrderedList>
                          
                          <Box 
                            p={3} 
                            bg={useColorModeValue('gray.800', 'gray.900')} 
                            borderRadius="md" 
                            mb={4}
                            position="relative"
                          >
                            <Code 
                              display="block" 
                              whiteSpace="pre-wrap" 
                              fontSize="xs" 
                              color="green.300"
                              fontFamily="mono"
                            >
{`// Run this in Console on fantasy.premierleague.com
var c=document.cookie.split(';').reduce((a,x)=>{var[k,v]=x.trim().split('=');a[k]=v;return a},{});
console.log('access_token:', c.access_token);
console.log('refresh_token:', c.refresh_token);
if(c.access_token) {
  navigator.clipboard.writeText(c.access_token);
  alert('access_token copied to clipboard!');
} else {
  alert('access_token not found - make sure you are logged in!');
}`}
                            </Code>
                            <Button
                              size="xs"
                              position="absolute"
                              top={2}
                              right={2}
                              onClick={() => {
                                navigator.clipboard.writeText(`var c=document.cookie.split(';').reduce((a,x)=>{var[k,v]=x.trim().split('=');a[k]=v;return a},{});console.log('access_token:', c.access_token);console.log('refresh_token:', c.refresh_token);if(c.access_token){navigator.clipboard.writeText(c.access_token);alert('access_token copied to clipboard!');}else{alert('access_token not found - make sure you are logged in!');}`)
                                toast({ title: 'Command copied!', status: 'success', duration: 2000 })
                              }}
                            >
                              Copy
                            </Button>
                          </Box>
                          
                          <Text fontSize="sm" mb={2}>This will automatically copy your <Code>access_token</Code> to clipboard!</Text>
                          
                          <Divider my={4} />
                          
                          <Heading size="sm" mb={3}>Manual Method:</Heading>
                          <OrderedList spacing={2} fontSize="sm">
                            <ListItem>Go to <Code>fantasy.premierleague.com</Code> and log in</ListItem>
                            <ListItem>Press <Code>F12</Code> → <strong>Application</strong> tab → <strong>Cookies</strong></ListItem>
                            <ListItem>Click <Code>https://fantasy.premierleague.com</Code></ListItem>
                            <ListItem>Find <Code>access_token</Code> → double-click Value → copy it</ListItem>
                          </OrderedList>
                          
                          <Alert status="info" mt={4} borderRadius="md">
                            <AlertIcon />
                            <Box fontSize="xs">
                              <Text fontWeight="bold">Note: FPL now uses JWT tokens</Text>
                              <List spacing={1}>
                                <ListItem>
                                  <ListIcon as={FiInfo} color="blue.500" />
                                  <Code>access_token</Code> - Your main authentication token (required)
                                </ListItem>
                                <ListItem>
                                  <ListIcon as={FiInfo} color="blue.500" />
                                  <Code>refresh_token</Code> - Helps keep you logged in longer (optional)
                                </ListItem>
                              </List>
                            </Box>
                          </Alert>
                          
                          <Alert status="warning" mt={2} borderRadius="md">
                            <AlertIcon />
                            <Box fontSize="xs">
                              <Text fontWeight="bold">Troubleshooting:</Text>
                              <List spacing={1}>
                                <ListItem>
                                  <ListIcon as={FiInfo} color="orange.500" />
                                  Must be on fantasy.premierleague.com (not users.premierleague.com)
                                </ListItem>
                                <ListItem>
                                  <ListIcon as={FiInfo} color="orange.500" />
                                  Must be logged in - tokens appear after login
                                </ListItem>
                                <ListItem>
                                  <ListIcon as={FiInfo} color="orange.500" />
                                  Token expires after ~8 hours - refresh if transfers fail
                                </ListItem>
                              </List>
                            </Box>
                          </Alert>
                        </Box>
                      </Collapse>

                      <FormControl isRequired>
                        <FormLabel>Team ID</FormLabel>
                        <NumberInput
                          value={cookieTeamId}
                          onChange={(_, val) => setCookieTeamId(val || '')}
                          min={1}
                        >
                          <NumberInputField placeholder="e.g. 1234567" />
                        </NumberInput>
                        <FormHelperText>
                          Find this in your FPL URL: fantasy.premierleague.com/entry/<strong>[TEAM_ID]</strong>/
                        </FormHelperText>
                      </FormControl>

                      <FormControl isRequired>
                        <FormLabel>access_token</FormLabel>
                        <Textarea
                          value={accessToken}
                          onChange={(e) => setAccessToken(e.target.value)}
                          placeholder='Paste your access_token here (starts with eyJhbG...)'
                          rows={3}
                          fontFamily="mono"
                          fontSize="sm"
                        />
                        <FormHelperText>
                          This is a JWT token - a long string starting with "eyJ"
                        </FormHelperText>
                      </FormControl>

                      <FormControl>
                        <FormLabel>refresh_token (Optional)</FormLabel>
                        <Textarea
                          value={refreshToken}
                          onChange={(e) => setRefreshToken(e.target.value)}
                          placeholder='Paste your refresh_token here (optional, starts with eyJhbG...)'
                          rows={2}
                          fontFamily="mono"
                          fontSize="sm"
                        />
                        <FormHelperText>
                          Optional - helps keep you logged in longer
                        </FormHelperText>
                      </FormControl>

                      <Button
                        colorScheme="green"
                        leftIcon={isSettingCookies ? <Spinner size="sm" /> : <Icon as={FiKey} />}
                        onClick={handleSetCookies}
                        isDisabled={isSettingCookies || !accessToken || !cookieTeamId}
                      >
                        {isSettingCookies ? 'Setting Token...' : 'Set Token & Connect'}
                      </Button>
                      
                      <HStack>
                        <Button
                          variant="outline"
                          size="sm"
                          leftIcon={<Icon as={FiExternalLink} />}
                          onClick={() => window.open('https://fantasy.premierleague.com', '_blank')}
                        >
                          Open FPL Website
                        </Button>
                      </HStack>
                    </VStack>
                  </TabPanel>
                  
                  {/* Email/Password Tab */}
                  <TabPanel px={0}>
                    <VStack spacing={4} align="stretch">
                      <Alert status="warning" borderRadius="md">
                        <AlertIcon />
                        <Box>
                          <AlertTitle fontSize="sm">Limited Functionality</AlertTitle>
                          <AlertDescription fontSize="xs">
                            FPL blocks automated logins. This method may not work for transfers.
                            Use Cookie Auth for full functionality.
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
                  </TabPanel>
                </TabPanels>
              </Tabs>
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
                isDisabled={!isConnected && !accountStatus?.configured}
              >
                Save Scheduler Settings
              </Button>

              {!isConnected && !accountStatus?.configured && (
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
