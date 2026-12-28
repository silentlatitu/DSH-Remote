// SPDX-License-Identifier: Apache-2.0
export interface Session {
  id: string;
  title: string;
  cwd: string;
  running: boolean;
  updatedAt: number;
  model: string;
  permission: string;
  pinned: boolean;
  archived: boolean;
}

export interface FileRef {
  id: string;
  name: string;
  size: number;
}

export interface Message {
  role: string;
  seq: number;
  messageId: string;
  text: string;
  reasoning: string;
  images?: string[];
  files?: FileRef[];
}

export interface Endpoint {
  url: string;
  type: string;
  ip: string;
  mac: string;
}

export interface StreamFrame {
  type: string;
  seq: number;
  text: string;
}

export interface PairPayload {
  type: string;
  v: number;
  token: string;
  servers: string[];
}
