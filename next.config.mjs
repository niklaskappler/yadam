export default {
  allowedDevOrigins: ["127.0.0.1", ...(process.env.YADAM_NETWORK_HOSTS || "").split(",").filter(Boolean)],
  agentRules: false,
  devIndicators: false,
  experimental: { agentUpgrade: false },
};
