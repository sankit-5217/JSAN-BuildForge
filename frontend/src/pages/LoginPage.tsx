import { useState, useEffect } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import { useAuthStore } from '../store';
import { Github, Loader2, Monitor } from 'lucide-react';

const ENTA_CONFIG = {
  clientId: import.meta.env.VITE_ENTRA_CLIENT_ID || '',
  tenantId: import.meta.env.VITE_ENTRA_TENANT_ID || '',
  redirectUri: `${window.location.origin}/auth/callback`,
  scopes: 'openid profile email offline_access',
};

const ENTA_AUTH_URL = `https://login.microsoftonline.com/${ENTA_CONFIG.tenantId}/oauth2/v2.0/authorize`;

export function LoginPage() {
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const { login, initializeAuth } = useAuthStore();

  const [isLoading, setIsLoading] = useState(false);
  const [error, setErrorState] = useState<string | null>(null);
  const [showConfigWarning, setShowConfigWarning] = useState(false);

  useEffect(() => {
    // Check if we're returning from Entra ID with a code
    const code = searchParams.get('code');
    const authError = searchParams.get('error');

    if (authError) {
      setErrorState(`Authentication failed: ${authError}`);
      return;
    }

    if (code) {
      // Exchange code for token (in real app, this would be done server-side)
      // For demo, we'll simulate with a mock token
      handleEntraCallback(code);
    } else {
      // Initialize auth state
      initializeAuth().then(() => {
        const { isAuthenticated } = useAuthStore.getState();
        if (isAuthenticated) {
          navigate('/projects');
        }
      });
    }
  }, [searchParams, navigate, initializeAuth]);

  const handleEntraCallback = async (code: string) => {
    setIsLoading(true);
    setErrorState(null);

    try {
      // In a real implementation, you'd exchange the code for a token server-side
      // For now, we'll create a mock token for demo purposes
      const mockAccessToken = `mock_token_${code}`;
      await login(mockAccessToken);
      navigate('/projects');
    } catch (err: any) {
      setErrorState(err.response?.data?.message || 'Login failed');
    } finally {
      setIsLoading(false);
    }
  };

  const handleEntraLogin = () => {
    if (!ENTA_CONFIG.clientId || !ENTA_CONFIG.tenantId) {
      setShowConfigWarning(true);
      return;
    }

    const state = crypto.randomUUID();
    sessionStorage.setItem('oauth_state', state);

    const params = new URLSearchParams({
      client_id: ENTA_CONFIG.clientId,
      response_type: 'code',
      redirect_uri: ENTA_CONFIG.redirectUri,
      scope: ENTA_CONFIG.scopes,
      state,
      response_mode: 'query',
    });

    window.location.href = `${ENTA_AUTH_URL}?${params.toString()}`;
  };

  const handleDemoLogin = async () => {
    setIsLoading(true);
    setErrorState(null);

    try {
      // Demo login with a mock token
      await login('demo_token_dev1');
      navigate('/projects');
    } catch (err: any) {
      setErrorState(err.response?.data?.message || 'Demo login failed');
    } finally {
      setIsLoading(false);
    }
  };

  const { isAuthenticated } = useAuthStore();

  // If already authenticated, redirect
  useEffect(() => {
    if (isAuthenticated && !searchParams.get('code')) {
      navigate('/projects');
    }
  }, [isAuthenticated, navigate, searchParams]);

  return (
    <div className="min-h-screen bg-gray-50 flex flex-col justify-center py-12 sm:px-6 lg:px-8">
      <div className="sm:mx-auto sm:w-full sm:max-w-md">
        <div className="flex justify-center">
          <svg className="h-12 w-12 text-primary-600" fill="currentColor" viewBox="0 0 24 24">
            <path d="M12 2C6.48 2 2 6.48 2 12s4.48 10 10 10 10-4.48 10-10S17.52 2 12 2zm-2 15l-5-5 1.41-1.41L10 14.17l7.59-7.59L19 8l-9 9z" />
          </svg>
        </div>
        <h2 className="mt-6 text-center text-3xl font-extrabold text-gray-900">BuildForge</h2>
        <p className="mt-2 text-center text-sm text-gray-600">CI/CD Platform for Mobile Apps</p>
      </div>

      <div className="mt-8 sm:mx-auto sm:w-full sm:max-w-md">
        <div className="bg-white py-8 px-6 shadow sm:rounded-lg sm:px-10">
          <div className="space-y-6">
            {error && (
              <div className="bg-red-50 border border-red-200 text-red-700 px-4 py-3 rounded-lg text-sm" role="alert">
                {error}
              </div>
            )}

            {showConfigWarning && (
              <div className="bg-yellow-50 border border-yellow-200 text-yellow-700 px-4 py-3 rounded-lg text-sm" role="alert">
                <strong>Entra ID not configured.</strong> Set VITE_ENTRA_CLIENT_ID and VITE_ENTRA_TENANT_ID environment variables.
                <button onClick={() => setShowConfigWarning(false)} className="ml-2 text-yellow-700 hover:underline">Dismiss</button>
              </div>
            )}

            <div>
              <button
                onClick={handleEntraLogin}
                disabled={isLoading || !ENTA_CONFIG.clientId || !ENTA_CONFIG.tenantId}
                className="w-full flex items-center justify-center gap-3 px-4 py-3 border border-gray-300 rounded-lg text-sm font-medium text-gray-700 bg-white hover:bg-gray-50 focus:outline-none focus:ring-2 focus:ring-primary-500 focus:ring-offset-2 disabled:opacity-50 disabled:cursor-not-allowed"
              >
                <Monitor className="h-5 w-5" />
                <span>Sign in with Microsoft Entra ID</span>
              </button>
            </div>

            <div className="relative">
              <div className="absolute inset-0 flex items-center">
                <div className="w-full border-t border-gray-300" />
              </div>
              <div className="relative flex justify-center text-sm">
                <span className="px-2 bg-white text-gray-500">Or continue with</span>
              </div>
            </div>

            <div className="space-y-3">
              <button
                onClick={handleDemoLogin}
                disabled={isLoading}
                className="w-full flex items-center justify-center gap-3 px-4 py-3 border border-gray-300 rounded-lg text-sm font-medium text-gray-700 bg-white hover:bg-gray-50 focus:outline-none focus:ring-2 focus:ring-primary-500 focus:ring-offset-2 disabled:opacity-50 disabled:cursor-not-allowed"
              >
                <Github className="h-5 w-5" />
                <span>Demo Login (Dev User)</span>
              </button>
            </div>
          </div>

          {isLoading && (
            <div className="mt-6 flex justify-center">
              <Loader2 className="h-8 w-8 animate-spin text-primary-600" />
            </div>
          )}
        </div>

        <p className="mt-6 text-center text-sm text-gray-500">
          BuildForge v1.0.0 - Week 6
        </p>
      </div>
    </div>
  );
}