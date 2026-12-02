// src/pages/VerifyPage.tsx
import { useState, useEffect } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { useSignUp, useSignIn } from "@clerk/clerk-react";
import { Input } from "../components/ui/Input";
import { Button } from "../components/ui/Button";

export const VerifyPage = () => {
  const [verificationCode, setVerificationCode] = useState("");
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [pendingData, setPendingData] = useState<any>(null);
  const [searchParams] = useSearchParams();
  const isSignIn2FA = searchParams.get("mode") === "signin";
  const { signUp, isLoaded: isSignUpLoaded, setActive: setSignUpActive } = useSignUp();
  const { signIn, isLoaded: isSignInLoaded, setActive: setSignInActive } = useSignIn();
  const isLoaded = isSignIn2FA ? isSignInLoaded : isSignUpLoaded;
  const navigate = useNavigate();

  useEffect(() => {
    if (isSignIn2FA) {
      const data = localStorage.getItem('pendingSignIn2FA');
      if (data) {
        setPendingData(JSON.parse(data));
      } else {
        navigate('/login');
      }
      return;
    }

    // Get stored registration data
    const data = localStorage.getItem('pendingRegistration');
    if (data) {
      setPendingData(JSON.parse(data));
    } else {
      // No pending registration, redirect to signup
      navigate('/register');
    }
  }, [navigate, isSignIn2FA]);

  const handleVerify = async (e: React.FormEvent) => {
    e.preventDefault();
    
    if (!verificationCode || !isLoaded) {
      return;
    }
    
    setIsLoading(true);
    setError(null);
    
    try {
      if (isSignIn2FA) {
        if (!signIn) return;
        const result = await signIn.attemptSecondFactor({
          strategy: "email_code",
          code: verificationCode,
        });

        if (result.status === "complete") {
          localStorage.removeItem('pendingSignIn2FA');
          if (result.createdSessionId) {
            await setSignInActive({ session: result.createdSessionId });
          }
          sessionStorage.setItem('justVerified', 'true');
          navigate('/prediction');
        } else {
          setError("Verification couldn't be completed. Please try again.");
        }
        return;
      }

      if (!signUp) return;
      // Attempt verification
      const result = await signUp.attemptEmailAddressVerification({
        code: verificationCode,
      });
      
      if (result.status === "complete") {
        // User has been created and is logged in
        localStorage.removeItem('pendingRegistration');
        
        // Activate the Clerk session for the user
        if (result.createdSessionId) {
          await setSignUpActive({ session: result.createdSessionId });
        }
        
        // Set a flag to bypass authentication checks during the redirect
        sessionStorage.setItem('justVerified', 'true');
        
        // Use navigate since this is a component within Router context
        navigate('/prediction');
      } else {
        console.log("Verification result:", result);
        setError("Verification couldn't be completed. Please try again.");
      }
    } catch (err: any) {
      console.error("Verification error:", err);
      setError(err.errors?.[0]?.longMessage || err.errors?.[0]?.message || err.message || "Failed to verify email");
    } finally {
      setIsLoading(false);
    }
  };

  const handleResend = async () => {
    if (!isLoaded) {
      return;
    }
    
    setIsLoading(true);
    setError(null);
    
    try {
      if (isSignIn2FA) {
        if (!signIn) return;
        await signIn.prepareSecondFactor({
          strategy: "email_code",
        });
      } else {
        if (!signUp) return;
        // Resend verification code
        await signUp.prepareEmailAddressVerification({
          strategy: "email_code",
        });
      }
      
      // Show success message
      alert("Verification code resent. Please check your email.");
    } catch (err: any) {
      console.error("Resend error:", err);
      setError(err.errors?.[0]?.longMessage || err.errors?.[0]?.message || err.message || "Failed to resend verification code");
    } finally {
      setIsLoading(false);
    }
  };

  return (
    <div className="flex min-h-screen items-center justify-center bg-background p-4">
      <div className="w-full max-w-md rounded-lg border border-border bg-card p-8 shadow-sm">
        <div className="mb-6 text-center">
          <h1 className="text-2xl font-bold">Verify Your Email</h1>
          <p className="mt-2 text-muted-foreground">
            We've sent a verification code to {pendingData?.email}. Please enter it below.
          </p>
        </div>
        
        {error && (
          <div className="mb-4 rounded-md bg-red-50 p-3 text-sm text-red-500 dark:bg-red-900/30 dark:text-red-300">
            {error}
          </div>
        )}
        
        <form onSubmit={handleVerify}>
          <div className="mb-4">
            <label htmlFor="code" className="mb-2 block text-sm font-medium">
              Verification Code
            </label>
            <Input
              id="code"
              type="text"
              placeholder="Enter your verification code"
              value={verificationCode}
              onChange={(e) => setVerificationCode(e.target.value)}
              required
            />
          </div>
          
          <Button 
            type="submit" 
            className="w-full"
            disabled={isLoading}
          >
            {isLoading ? "Verifying..." : "Verify Email"}
          </Button>
        </form>
        
        <div className="mt-4 text-center">
          <button
            onClick={handleResend}
            className="text-sm text-primary hover:underline"
            disabled={isLoading}
            type="button"
          >
            Didn't receive a code? Resend
          </button>
        </div>
        
        <div className="mt-4 text-center">
          <button
            onClick={() => navigate('/register')}
            className="text-sm text-muted-foreground hover:underline"
            type="button"
          >
            Start over with registration
          </button>
        </div>
      </div>
    </div>
  );
};