import mongoose from "mongoose";
import User from "../models/User.js";
import { redactMongoUri } from "./securityConfig.js";
import {
  recordMongoCommand,
  requestPerformanceContext,
} from "../utils/performanceMetrics.js";

const activeMongoCommands = new Map();

const attachMongoPerformanceListeners = (client) => {
  client.on("commandStarted", (event) => {
    activeMongoCommands.set(event.requestId, {
      startedAt: performance.now(),
      context: requestPerformanceContext.getStore(),
    });
  });

  const finishCommand = (event) => {
    const command = activeMongoCommands.get(event.requestId);
    if (!command) return;
    activeMongoCommands.delete(event.requestId);
    recordMongoCommand(performance.now() - command.startedAt, command.context);
  };

  client.on("commandSucceeded", finishCommand);
  client.on("commandFailed", finishCommand);
};

export const connectDB = async () => {
  const mongoUri =
    process.env.MONGO_URI?.trim() || "mongodb://127.0.0.1:27017/reallens_ai";

  try {
    const conn = await mongoose.connect(mongoUri, {
      serverSelectionTimeoutMS: 5000,
      monitorCommands: true,
    });
    try {
      await User.createCollection();
    } catch (error) {
      if (error.code !== 48) throw error;
    }
    attachMongoPerformanceListeners(conn.connection.getClient());
    console.log(
      `[MongoDB] Database connected successfully: ${conn.connection.host}`,
    );
  } catch (error) {
    const safeErrorMsg = redactMongoUri(
      error.message || "Unknown database connection error",
    );
    console.error(
      `[MongoDB] Connection failed: ${safeErrorMsg}. The server will not start without durable database storage.`,
    );
    throw new Error(`MongoDB connection failed: ${safeErrorMsg}`, {
      cause: error,
    });
  }
};
