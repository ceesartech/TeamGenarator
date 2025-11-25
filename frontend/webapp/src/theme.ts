import { extendTheme, type ThemeConfig } from '@chakra-ui/react'

const config: ThemeConfig = {
  initialColorMode: 'dark',
  useSystemColorMode: false,
}

const theme = extendTheme({
  config,
  fonts: {
    heading: '"Outfit", sans-serif',
    body: '"Outfit", sans-serif',
    mono: '"JetBrains Mono", monospace',
  },
  colors: {
    brand: {
      50: '#e8f5e9',
      100: '#c8e6c9',
      200: '#a5d6a7',
      300: '#81c784',
      400: '#66bb6a',
      500: '#37003c', // FPL Purple
      600: '#2d0033',
      700: '#23002a',
      800: '#1a0020',
      900: '#100016',
    },
    accent: {
      50: '#fff8e1',
      100: '#ffecb3',
      200: '#ffe082',
      300: '#ffd54f',
      400: '#ffca28',
      500: '#00ff87', // FPL Lime
      600: '#00e57a',
      700: '#00cc6d',
      800: '#00b360',
      900: '#009953',
    },
    pitch: {
      light: '#2d8a47',
      dark: '#1e5c30',
    },
  },
  styles: {
    global: (props: { colorMode: string }) => ({
      body: {
        bg: props.colorMode === 'dark' ? 'gray.900' : 'gray.50',
        color: props.colorMode === 'dark' ? 'white' : 'gray.800',
      },
    }),
  },
  components: {
    Button: {
      defaultProps: {
        colorScheme: 'green',
      },
      variants: {
        primary: () => ({
          bg: 'accent.500',
          color: 'brand.500',
          fontWeight: '600',
          _hover: {
            bg: 'accent.400',
            transform: 'translateY(-2px)',
            boxShadow: 'lg',
          },
          _active: {
            bg: 'accent.600',
            transform: 'translateY(0)',
          },
        }),
        secondary: ({ colorMode }: { colorMode: string }) => ({
          bg: colorMode === 'dark' ? 'gray.700' : 'gray.200',
          color: colorMode === 'dark' ? 'white' : 'gray.800',
          _hover: {
            bg: colorMode === 'dark' ? 'gray.600' : 'gray.300',
          },
        }),
      },
    },
    Card: {
      baseStyle: (props: { colorMode: string }) => ({
        container: {
          bg: props.colorMode === 'dark' ? 'gray.800' : 'white',
          borderRadius: 'xl',
          boxShadow: props.colorMode === 'dark' ? 'dark-lg' : 'md',
          border: '1px solid',
          borderColor: props.colorMode === 'dark' ? 'gray.700' : 'gray.200',
        },
      }),
    },
    Table: {
      variants: {
        striped: (props: { colorMode: string }) => ({
          tbody: {
            tr: {
              '&:nth-of-type(odd)': {
                bg: props.colorMode === 'dark' ? 'gray.800' : 'gray.50',
              },
            },
          },
        }),
      },
    },
  },
})

export default theme

