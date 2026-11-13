import React, { useEffect, useRef, useState } from "react";
import {
  Alert,
  Box,
  Button,
  Card,
  CardContent,
  Chip,
  CircularProgress,
  Divider,
  Paper,
  Stack,
  TextField,
  Typography,
} from "@mui/material";
import { Send as SendIcon, AutoAwesome as AutoAwesomeIcon } from "@mui/icons-material";
import { studentChat } from "../../api/api";

const suggestedPrompts = [
  "Which internships are best for me?",
  "Why is my top internship ranked #1?",
  "What skills am I missing for the top match?",
  "Compare my top two internship options.",
  "What is the status of my applications?",
];

const initialMessages = [
  {
    role: "assistant",
    text: "I can explain your internship matches, highlight skill gaps, compare roles, and summarize applications.",
  },
];

const StudentChatbot = ({
  resumeText,
  studentName,
  studentEmail,
  userLocation,
  socialCategory,
  pastParticipation,
  applications = [],
}) => {
  const [messages, setMessages] = useState(initialMessages);
  const [inputValue, setInputValue] = useState("");
  const [isSending, setIsSending] = useState(false);
  const [error, setError] = useState("");
  const bottomRef = useRef(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, isSending]);

  const submitMessage = async (messageText) => {
    const trimmedMessage = (messageText || "").trim();
    if (!trimmedMessage || isSending) {
      return;
    }

    const nextUserMessage = { role: "user", text: trimmedMessage };
    setMessages((currentMessages) => [...currentMessages, nextUserMessage]);
    setInputValue("");
    setError("");
    setIsSending(true);

    try {
      const response = await studentChat({
        message: trimmedMessage,
        resume_text: resumeText,
        student_name: studentName,
        student_email: studentEmail,
        location: userLocation,
        social_category: socialCategory,
        past_participation: pastParticipation,
        applications,
      });

      setMessages((currentMessages) => [
        ...currentMessages,
        {
          role: "assistant",
          text: response.answer,
          sources: response.sources || [],
        },
      ]);
    } catch (requestError) {
      const fallbackMessage = requestError?.message || "Failed to get assistant response.";
      setError(fallbackMessage);
      setMessages((currentMessages) => [
        ...currentMessages,
        {
          role: "assistant",
          text: "I could not reach the assistant right now. Please try again in a moment.",
        },
      ]);
    } finally {
      setIsSending(false);
    }
  };

  return (
    <Card
      variant="outlined"
      sx={{
        borderRadius: 4,
        overflow: "hidden",
        border: "1px solid rgba(25, 118, 210, 0.18)",
        background: "linear-gradient(180deg, rgba(248,250,252,0.95) 0%, rgba(255,255,255,1) 100%)",
      }}
    >
      <CardContent sx={{ p: { xs: 2, md: 3 } }}>
        <Stack spacing={2.5}>
          <Box>
            <Stack direction="row" spacing={1.5} alignItems="center" sx={{ mb: 1 }}>
              <Box
                sx={{
                  width: 42,
                  height: 42,
                  borderRadius: "50%",
                  display: "grid",
                  placeItems: "center",
                  color: "white",
                  background: "linear-gradient(135deg, #0f172a 0%, #2563eb 100%)",
                  boxShadow: "0 12px 24px rgba(37, 99, 235, 0.25)",
                }}
              >
                <AutoAwesomeIcon />
              </Box>
              <Box>
                <Typography variant="h6" sx={{ fontWeight: 700 }}>
                  AI Internship Assistant
                </Typography>
                <Typography variant="body2" color="text.secondary">
                  Student-only chat for recommendations, explanations, skill gaps, and application status.
                </Typography>
              </Box>
            </Stack>
            {!resumeText && (
              <Alert severity="info" sx={{ mt: 2 }}>
                Upload or paste your resume to get personalized answers. You can still ask general internship questions.
              </Alert>
            )}
          </Box>

          <Box
            sx={{
              borderRadius: 3,
              border: "1px solid rgba(15, 23, 42, 0.08)",
              bgcolor: "rgba(248, 250, 252, 0.9)",
              minHeight: 420,
              maxHeight: 420,
              overflowY: "auto",
              p: 2,
            }}
          >
            <Stack spacing={1.5}>
              {messages.map((message, index) => (
                <Box
                  key={`${message.role}-${index}`}
                  sx={{
                    display: "flex",
                    justifyContent: message.role === "user" ? "flex-end" : "flex-start",
                  }}
                >
                  <Paper
                    elevation={0}
                    sx={{
                      maxWidth: "88%",
                      p: 1.6,
                      borderRadius: 3,
                      color: message.role === "user" ? "#fff" : "text.primary",
                      bgcolor: message.role === "user" ? "#2563eb" : "white",
                      border: message.role === "user" ? "none" : "1px solid rgba(15, 23, 42, 0.08)",
                      boxShadow: message.role === "user" ? "0 12px 24px rgba(37, 99, 235, 0.22)" : "none",
                      whiteSpace: "pre-line",
                    }}
                  >
                    <Typography variant="body2" sx={{ lineHeight: 1.7 }}>
                      {message.text}
                    </Typography>

                    {message.role === "assistant" && Array.isArray(message.sources) && message.sources.length > 0 && (
                      <Box sx={{ mt: 1.5 }}>
                        <Divider sx={{ mb: 1.5 }} />
                        <Stack spacing={1}>
                          {message.sources.slice(0, 3).map((source, sourceIndex) => (
                            <Box
                              key={`${source.role}-${sourceIndex}`}
                              sx={{
                                p: 1.2,
                                borderRadius: 2,
                                bgcolor: "rgba(37, 99, 235, 0.04)",
                                border: "1px solid rgba(37, 99, 235, 0.12)",
                              }}
                            >
                              <Stack direction="row" justifyContent="space-between" spacing={1} alignItems="center">
                                <Box>
                                  <Typography variant="subtitle2" sx={{ fontWeight: 700 }}>
                                    {source.role}
                                  </Typography>
                                  <Typography variant="caption" color="text.secondary">
                                    {source.company} {source.location ? `• ${source.location}` : ""}
                                  </Typography>
                                </Box>
                                <Chip label={`${source.match_score}%`} color="primary" size="small" />
                              </Stack>
                              {source.matched_skills?.length > 0 && (
                                <Stack direction="row" spacing={0.8} flexWrap="wrap" sx={{ mt: 1 }} useFlexGap>
                                  {source.matched_skills.slice(0, 3).map((skill) => (
                                    <Chip key={skill} label={skill} size="small" variant="outlined" sx={{ mb: 0.5 }} />
                                  ))}
                                </Stack>
                              )}
                            </Box>
                          ))}
                        </Stack>
                      </Box>
                    )}
                  </Paper>
                </Box>
              ))}
              {isSending && (
                <Box sx={{ display: "flex", justifyContent: "flex-start" }}>
                  <Paper
                    elevation={0}
                    sx={{
                      p: 1.6,
                      borderRadius: 3,
                      bgcolor: "white",
                      border: "1px solid rgba(15, 23, 42, 0.08)",
                    }}
                  >
                    <Stack direction="row" spacing={1.25} alignItems="center">
                      <CircularProgress size={18} />
                      <Typography variant="body2" color="text.secondary">
                        Thinking about your matches...
                      </Typography>
                    </Stack>
                  </Paper>
                </Box>
              )}
              <div ref={bottomRef} />
            </Stack>
          </Box>

          <Box>
            <Stack direction="row" spacing={1} sx={{ mb: 1.5 }} useFlexGap flexWrap="wrap">
              {suggestedPrompts.map((prompt) => (
                <Chip
                  key={prompt}
                  label={prompt}
                  onClick={() => submitMessage(prompt)}
                  variant="outlined"
                  clickable
                  sx={{ bgcolor: "white" }}
                />
              ))}
            </Stack>

            <Stack direction={{ xs: "column", sm: "row" }} spacing={1.5} alignItems="stretch">
              <TextField
                fullWidth
                value={inputValue}
                onChange={(event) => setInputValue(event.target.value)}
                placeholder="Ask about internships, skill gaps, or applications..."
                onKeyDown={(event) => {
                  if (event.key === "Enter" && !event.shiftKey) {
                    event.preventDefault();
                    submitMessage(inputValue);
                  }
                }}
              />
              <Button
                variant="contained"
                onClick={() => submitMessage(inputValue)}
                disabled={isSending || !inputValue.trim()}
                startIcon={isSending ? <CircularProgress size={18} color="inherit" /> : <SendIcon />}
                sx={{ minWidth: 140 }}
              >
                Send
              </Button>
            </Stack>
            {error && (
              <Alert severity="error" sx={{ mt: 1.5 }}>
                {error}
              </Alert>
            )}
          </Box>
        </Stack>
      </CardContent>
    </Card>
  );
};

export default StudentChatbot;
