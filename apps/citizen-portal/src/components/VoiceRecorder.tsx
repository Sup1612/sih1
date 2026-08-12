import React, { useState, useRef, useEffect } from 'react';
import { Mic, Square, Send, MapPin, AlertCircle, RefreshCw, FileText, CheckCircle2 } from 'lucide-react';
import { ComplaintResult, LanguageCode } from '../types';

interface VoiceRecorderProps {
  currentLanguage: LanguageCode;
  onComplaintCreated: (complaint: ComplaintResult) => void;
}

export const VoiceRecorder: React.FC<VoiceRecorderProps> = ({
  currentLanguage,
  onComplaintCreated
}) => {
  const [isRecording, setIsRecording] = useState(false);
  const [recordingTime, setRecordingTime] = useState(0);
  const [audioBlob, setAudioBlob] = useState<Blob | null>(null);
  const [audioUrl, setAudioUrl] = useState<string | null>(null);
  const [textInput, setTextInput] = useState('');
  const [citizenPhone, setCitizenPhone] = useState('+919876543210');
  const [location, setLocation] = useState<{ lat: number; long: number } | null>(null);
  const [isGettingLocation, setIsGettingLocation] = useState(false);
  const [locationAddress, setLocationAddress] = useState<string>('');
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const mediaRecorderRef = useRef<MediaRecorder | null>(null);
  const audioChunksRef = useRef<Blob[]>([]);
  const timerRef = useRef<number | null>(null);

  // Auto-detect Geolocation
  const handleGetLocation = () => {
    if (!navigator.geolocation) {
      setErrorMsg('Geolocation is not supported by your browser.');
      return;
    }
    setIsGettingLocation(true);
    setErrorMsg(null);

    navigator.geolocation.getCurrentPosition(
      (position) => {
        const coords = {
          lat: parseFloat(position.coords.latitude.toFixed(6)),
          long: parseFloat(position.coords.longitude.toFixed(6))
        };
        setLocation(coords);
        setLocationAddress(`Lat: ${coords.lat}, Long: ${coords.long}`);
        setIsGettingLocation(false);
      },
      (err) => {
        console.warn('Geolocation warning, using default coords:', err.message);
        // Fallback coordinates (Bangalore City Center)
        const fallback = { lat: 12.9716, long: 77.5946 };
        setLocation(fallback);
        setLocationAddress(`Bangalore City Center (${fallback.lat}, ${fallback.long})`);
        setIsGettingLocation(false);
      },
      { timeout: 10000 }
    );
  };

  useEffect(() => {
    handleGetLocation();
  }, []);

  const startRecording = async () => {
    try {
      setErrorMsg(null);
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const mediaRecorder = new MediaRecorder(stream);
      mediaRecorderRef.current = mediaRecorder;
      audioChunksRef.current = [];

      mediaRecorder.ondataavailable = (event) => {
        if (event.data.size > 0) {
          audioChunksRef.current.push(event.data);
        }
      };

      mediaRecorder.onstop = () => {
        const audioBlob = new Blob(audioChunksRef.current, { type: 'audio/webm' });
        setAudioBlob(audioBlob);
        setAudioUrl(URL.createObjectURL(audioBlob));
      };

      mediaRecorder.start();
      setIsRecording(true);
      setRecordingTime(0);

      timerRef.current = window.setInterval(() => {
        setRecordingTime((prev) => prev + 1);
      }, 1000);
    } catch (err: any) {
      console.error('MediaRecorder permission error:', err);
      setErrorMsg('Microphone access denied or unavailable. Please use text input alternative below.');
    }
  };

  const stopRecording = () => {
    if (mediaRecorderRef.current && isRecording) {
      mediaRecorderRef.current.stop();
      mediaRecorderRef.current.stream.getTracks().forEach((track) => track.stop());
      setIsRecording(false);
      if (timerRef.current) clearInterval(timerRef.current);
    }
  };

  const clearAudio = () => {
    setAudioBlob(null);
    setAudioUrl(null);
    setRecordingTime(0);
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!audioBlob && (!textInput || !textInput.trim())) {
      setErrorMsg('Please record an audio clip or enter text describing your grievance.');
      return;
    }

    setIsSubmitting(true);
    setErrorMsg(null);

    try {
      const formData = new FormData();
      if (textInput && textInput.trim()) {
        formData.append('text', textInput.trim());
      }
      if (audioBlob) {
        formData.append('audio', audioBlob, 'grievance_voice.webm');
      }
      formData.append('citizen_phone', citizenPhone);
      if (location) {
        formData.append('lat', location.lat.toString());
        formData.append('long', location.long.toString());
      }

      const response = await fetch('http://127.0.0.1:8000/api/complaints', {
        method: 'POST',
        body: formData
      });

      if (!response.ok) {
        const errData = await response.json();
        throw new Error(errData.detail || 'Failed to submit grievance to gateway.');
      }

      const complaintResult: ComplaintResult = await response.json();
      onComplaintCreated(complaintResult);
      
      // Reset form
      clearAudio();
      setTextInput('');
    } catch (err: any) {
      console.error('Submission error:', err);
      setErrorMsg(err.message || 'Network error connecting to http://127.0.0.1:8000. Is the server active?');
    } finally {
      setIsSubmitting(false);
    }
  };

  const formatTime = (seconds: number) => {
    const mins = Math.floor(seconds / 60);
    const secs = seconds % 60;
    return `${mins.toString().padStart(2, '0')}:${secs.toString().padStart(2, '0')}`;
  };

  return (
    <div className="w-full max-w-xl mx-auto glass-card rounded-3xl p-6 sm:p-8 shadow-2xl border border-slate-800">
      <div className="flex items-center justify-between mb-6">
        <div>
          <h2 className="text-2xl font-bold text-slate-100 flex items-center gap-2">
            File Civic Grievance
          </h2>
          <p className="text-xs text-slate-400 mt-1">
            Speak in Hindi, Kannada, Tamil, Marathi or English — Groq AI will translate & categorize automatically.
          </p>
        </div>
      </div>

      {errorMsg && (
        <div className="mb-6 p-4 bg-rose-500/10 border border-rose-500/30 rounded-2xl flex items-start gap-3 text-rose-300 text-xs sm:text-sm">
          <AlertCircle className="w-5 h-5 shrink-0 text-rose-400 mt-0.5" />
          <span>{errorMsg}</span>
        </div>
      )}

      {/* Voice Recorder Pulse Button Area */}
      <div className="flex flex-col items-center justify-center p-8 bg-slate-900/60 rounded-3xl border border-slate-800/80 mb-6 relative overflow-hidden group">
        <div className="absolute inset-0 bg-gradient-to-b from-cyan-500/5 to-transparent pointer-events-none" />
        
        {isRecording ? (
          <div className="flex flex-col items-center">
            <button
              type="button"
              onClick={stopRecording}
              className="w-24 h-24 rounded-full bg-rose-600 hover:bg-rose-500 flex items-center justify-center pulse-ring text-white shadow-xl shadow-rose-900/50 transition-transform active:scale-95"
              aria-label="Stop recording"
            >
              <Square className="w-8 h-8 fill-current" />
            </button>
            <div className="mt-4 flex items-center gap-2">
              <span className="w-3 h-3 rounded-full bg-rose-500 animate-ping" />
              <span className="text-rose-400 font-mono font-bold text-lg">{formatTime(recordingTime)}</span>
              <span className="text-slate-400 text-xs">Recording...</span>
            </div>
          </div>
        ) : (
          <div className="flex flex-col items-center">
            <button
              type="button"
              onClick={startRecording}
              className="w-24 h-24 rounded-full bg-gradient-to-tr from-cyan-600 to-teal-500 hover:from-cyan-500 hover:to-teal-400 flex items-center justify-center text-white shadow-xl shadow-cyan-950/80 transition-all hover:scale-105 active:scale-95 group-hover:shadow-cyan-500/25"
              aria-label="Start recording audio grievance"
            >
              <Mic className="w-10 h-10 animate-pulse" />
            </button>
            <span className="mt-4 text-sm font-semibold text-slate-300">Tap to Record Voice Complaint</span>
            <span className="text-xs text-slate-500 mt-1">Regional language voice message supported</span>
          </div>
        )}

        {/* Audio Player Preview */}
        {audioUrl && !isRecording && (
          <div className="w-full mt-6 p-3 bg-slate-800/80 rounded-2xl flex items-center justify-between gap-3 border border-slate-700">
            <audio src={audioUrl} controls className="h-8 w-full max-w-xs" />
            <button
              type="button"
              onClick={clearAudio}
              className="text-xs text-slate-400 hover:text-rose-400 underline shrink-0 px-2"
            >
              Retake
            </button>
          </div>
        )}
      </div>

      {/* Alternative Text Area Input */}
      <div className="space-y-4">
        <div>
          <label className="block text-xs font-semibold uppercase tracking-wider text-slate-400 mb-2 flex items-center justify-between">
            <span className="flex items-center gap-1.5"><FileText className="w-3.5 h-3.5 text-cyan-400" /> Text Description Alternative</span>
            <span className="text-slate-500 lowercase font-normal">(optional if voice recorded)</span>
          </label>
          <textarea
            rows={3}
            value={textInput}
            onChange={(e) => setTextInput(e.target.value)}
            placeholder="Or type your complaint details here... (e.g. Deep dangerous pothole on MG Road near Metro Station)"
            className="w-full bg-slate-900/90 border border-slate-800 rounded-2xl p-4 text-sm text-slate-100 placeholder-slate-500 focus:outline-none focus:border-cyan-500/60 focus:ring-1 focus:ring-cyan-500/60 transition-all"
          />
        </div>

        {/* Contact Phone & Location Picker */}
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <div>
            <label className="block text-xs font-semibold text-slate-400 mb-1.5">Citizen Phone Number</label>
            <input
              type="text"
              value={citizenPhone}
              onChange={(e) => setCitizenPhone(e.target.value)}
              placeholder="+919876543210"
              className="w-full bg-slate-900/90 border border-slate-800 rounded-xl px-3.5 py-2.5 text-sm text-slate-100 focus:outline-none focus:border-cyan-500/60"
            />
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-400 mb-1.5">Geolocation Tagging</label>
            <button
              type="button"
              onClick={handleGetLocation}
              disabled={isGettingLocation}
              className="w-full bg-slate-900/90 border border-slate-800 hover:border-slate-700 rounded-xl px-3.5 py-2.5 text-xs text-slate-300 flex items-center justify-between gap-2"
            >
              <span className="truncate flex items-center gap-1.5 text-cyan-400 font-medium">
                <MapPin className="w-3.5 h-3.5 shrink-0" />
                {locationAddress || 'Detect Location'}
              </span>
              {isGettingLocation ? (
                <RefreshCw className="w-3.5 h-3.5 animate-spin text-slate-400 shrink-0" />
              ) : (
                <CheckCircle2 className="w-3.5 h-3.5 text-emerald-400 shrink-0" />
              )}
            </button>
          </div>
        </div>

        {/* Submit Button */}
        <button
          type="button"
          onClick={handleSubmit}
          disabled={isSubmitting || (!audioBlob && !textInput.trim())}
          className="w-full mt-6 py-4 px-6 bg-gradient-to-r from-cyan-500 to-blue-600 hover:from-cyan-400 hover:to-blue-500 text-white font-bold text-base rounded-2xl shadow-xl shadow-cyan-950/60 hover:shadow-cyan-500/20 flex items-center justify-center gap-2 transition-all disabled:opacity-50 disabled:cursor-not-allowed"
        >
          {isSubmitting ? (
            <>
              <RefreshCw className="w-5 h-5 animate-spin" />
              <span>Analyzing with Groq AI & Registering...</span>
            </>
          ) : (
            <>
              <Send className="w-5 h-5" />
              <span>Submit Grievance Now</span>
            </>
          )}
        </button>
      </div>
    </div>
  );
};
