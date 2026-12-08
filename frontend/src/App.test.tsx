import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, test } from 'vitest';

import App, { ApiClient } from './App';

const mockApi: ApiClient = {
  async health() {
    return {
      ok: true,
      database: 'ready',
      llm_provider: 'deepseek',
      model_available: false,
      web_search_available: false,
      knowledge_count: 9,
      metrics: {
        conversation_count: 2,
        message_count: 5,
        safety_count: 1,
        knowledge_count: 9
      }
    };
  },
  async assets() {
    return { assets: [{ name: 'glasses.jpg', url: '/assets/glasses.jpg' }] };
  },
  async knowledge() {
    return {
      chunks: [
        {
          id: 'type-c-displayport-connection',
          title: 'Type-C DisplayPort connection',
          category: 'connection',
          body: 'The glasses support Type-C DisplayPort output.',
          source: 'product-image.jpg',
          tags: ['Type-C', 'DisplayPort']
        }
      ]
    };
  },
  async settings() {
    return {
      top_k: 3,
      max_context_chunks: 5,
      safety_enabled: true,
      web_search_enabled: true,
      web_search_max_results: 4,
      language_mode: 'auto',
      answer_style: 'professional',
      system_prompt: '你是 AOC 智能眼镜客服，回答要准确、友好，并基于知识库说明产品能力。'
    };
  },
  async updateSettings(values) {
    return {
      top_k: values.top_k ?? 3,
      max_context_chunks: 5,
      safety_enabled: values.safety_enabled ?? true,
      web_search_enabled: values.web_search_enabled ?? true,
      web_search_max_results: values.web_search_max_results ?? 4,
      language_mode: 'auto',
      answer_style: 'professional',
      system_prompt: values.system_prompt ?? '你是 AOC 智能眼镜客服，回答要准确、友好，并基于知识库说明产品能力。'
    };
  },
  async conversations() {
    return {
      conversations: [
        {
          id: 'c1',
          title: '办公演示能用吗？',
          status: 'open',
          created_at: 1,
          updated_at: 2,
          latest_message: '基于资料来源的回答'
        }
      ]
    };
  },
  async chat() {
    return {
      conversation_id: 'c1',
      message_id: 'm1',
      answer: 'AOC 智能眼镜适合办公演示，可以提供私密的大屏工作空间。',
      blocked: false,
      safety_reason: 'allowed',
      sources: [
        {
          id: 'office',
          title: '办公与学习场景',
          category: 'scenario',
          source: 'product-image.jpg',
          snippet: '私密的大屏工作空间。',
          score: 12.2,
          tags: ['办公']
        }
      ],
      mode: 'fallback',
      latency_ms: 12
    };
  },
  async searchKnowledge() {
    return {
      results: [
        {
          score: 12.2,
          chunk: {
            id: 'office',
            title: '办公与学习场景',
            category: 'scenario',
            body: '私密的大屏工作空间。',
            source: 'product-image.jpg',
            tags: ['办公']
          }
        }
      ]
    };
  }
};

describe('App', () => {
  test('renders Chinese admin console without customer chat navigation', async () => {
    render(<App api={mockApi} mode="admin" />);

    expect(await screen.findByText('运营后台')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /数据看板/i })).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /Customer Chat/i })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /客户聊天/i })).not.toBeInTheDocument();
    expect(screen.getByText('FAQ 直答率')).toBeInTheDocument();
    expect(screen.getByText('知识片段')).toBeInTheDocument();
  });

  test('renders Chinese customer page with corner Agent flowchart, sends a chat message, and toggles full architecture modal', async () => {
    const user = userEvent.setup();
    render(<App api={mockApi} mode="customer" />);

    expect(await screen.findByText('智能眼镜在线顾问')).toBeInTheDocument();
    expect(screen.getByText('Agent 分层路由图')).toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: '展开架构图' }));
    expect(screen.getByRole('dialog', { name: /完整架构流程图/i })).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: '关闭架构图' }));
    expect(screen.queryByRole('dialog', { name: /完整架构流程图/i })).not.toBeInTheDocument();

    await user.type(screen.getByLabelText('输入消息'), '办公演示能用吗？');
    await user.click(screen.getByRole('button', { name: /发送/i }));

    await waitFor(() => {
      expect(screen.getByText(/私密的大屏工作空间/i)).toBeInTheDocument();
    });
    expect(screen.getByText('办公与学习场景')).toBeInTheDocument();
  });
});
