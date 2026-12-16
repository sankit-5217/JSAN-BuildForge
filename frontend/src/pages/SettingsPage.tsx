import { Shield, Server, Database, Key, Bell, Trash2 } from 'lucide-react';
import { Card, CardContent, CardHeader } from '../components/ui/Card';
import { Button } from '../components/ui/Button';
import { Input } from '../components/ui/Input';
import { Badge } from '../components/ui/Badge';

export function SettingsPage() {
  return (
    <div className="max-w-4xl space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-gray-900">Settings</h1>
        <p className="text-gray-500 mt-1">Manage your BuildForge configuration</p>
      </div>

      <Card>
        <CardHeader>
          <h2 className="text-lg font-semibold flex items-center gap-2">
            <Shield className="h-5 w-5" />
            General
          </h2>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="grid gap-4 md:grid-cols-2">
            <Input label="Organization Name" defaultValue="JSAN BuildForge" />
            <Input label="Default Timezone" defaultValue="UTC" />
          </div>
          <div className="grid gap-4 md:grid-cols-2">
            <Input label="Default Branch" defaultValue="main" />
            <Input label="Max Concurrent Builds" type="number" defaultValue="5" />
          </div>
          <Button>Save Changes</Button>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <h2 className="text-lg font-semibold flex items-center gap-2">
            <Database className="h-5 w-5" />
            Database
          </h2>
        </CardHeader>
        <CardContent className="space-y-4">
          <div>
            <p className="text-sm text-gray-600 mb-3">Current connection: PostgreSQL on localhost:5432</p>
            <Input label="DATABASE_URL" type="password" defaultValue="postgresql://postgres:postgres@localhost:5432/buildforge" />
            <p className="text-xs text-gray-500">Changes require server restart</p>
          </div>
        </CardContent>
      </Card>

      <Card>
        <CardHeader className="flex flex-row items-center justify-between">
          <h2 className="text-lg font-semibold flex items-center gap-2">
            <Server className="h-5 w-5" />
            Build Workers
          </h2>
          <Button size="sm">Add Worker</Button>
        </CardHeader>
        <CardContent>
          <div className="space-y-3">
            <div className="flex items-center justify-between p-3 bg-gray-50 rounded-lg">
              <div className="flex items-center gap-3">
                <div className="w-2 h-2 rounded-full bg-green-500" />
                <div>
                  <p className="font-medium">worker-1</p>
                  <p className="text-sm text-gray-500">android, docker • 2/2 parallel</p>
                </div>
              </div>
              <div className="flex items-center gap-2">
                <Badge variant="success">Online</Badge>
                <Button variant="ghost" size="sm">Configure</Button>
              </div>
            </div>
            <div className="flex items-center justify-between p-3 bg-gray-50 rounded-lg">
              <div className="flex items-center gap-3">
                <div className="w-2 h-2 rounded-full bg-gray-500" />
                <div>
                  <p className="font-medium">worker-2</p>
                  <p className="text-sm text-gray-500">ios, docker • 0/1 parallel</p>
                </div>
              </div>
              <div className="flex items-center gap-2">
                <Badge variant="gray">Offline</Badge>
                <Button variant="ghost" size="sm">Configure</Button>
              </div>
            </div>
          </div>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <h2 className="text-lg font-semibold flex items-center gap-2">
            <Key className="h-5 w-5" />
            API Keys
          </h2>
        </CardHeader>
        <CardContent className="space-y-4">
          <p className="text-sm text-gray-600">Manage API keys for CI/CD integration and webhooks.</p>
          <div className="space-y-3">
            <div className="flex items-center justify-between p-3 bg-gray-50 rounded-lg">
              <div>
                <p className="font-medium">GitHub Actions Key</p>
                <p className="text-sm text-gray-500">Created 2 days ago • Last used 1 hour ago</p>
              </div>
              <div className="flex items-center gap-2">
                <Badge variant="success">Active</Badge>
                <Button variant="ghost" size="sm">Revoke</Button>
              </div>
            </div>
            <div className="flex items-center justify-between p-3 bg-gray-50 rounded-lg">
              <div>
                <p className="font-medium">Deploy Webhook</p>
                <p className="text-sm text-gray-500">Created 1 week ago • Never used</p>
              </div>
              <div className="flex items-center gap-2">
                <Badge variant="warning">Unused</Badge>
                <Button variant="ghost" size="sm">Revoke</Button>
              </div>
            </div>
          </div>
          <Button variant="secondary">Generate New Key</Button>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <h2 className="text-lg font-semibold flex items-center gap-2">
            <Bell className="h-5 w-5" />
            Notifications
          </h2>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="flex items-center justify-between">
            <div>
              <p className="font-medium">Build Success</p>
              <p className="text-sm text-gray-500">Notify when builds complete successfully</p>
            </div>
            <label className="relative inline-flex items-center cursor-pointer">
              <input type="checkbox" className="sr-only peer" defaultChecked />
              <div className="w-11 h-6 bg-gray-200 peer-focus:outline-none peer-focus:ring-4 peer-focus:ring-primary-300 rounded-full peer peer-checked:after:translate-x-full peer-checked:after:border-white after:content-[''] after:absolute after:top-[2px] after:left-[2px] after:bg-white after:border-gray-300 after:border after:rounded-full after:h-5 after:w-5 after:transition-all peer-checked:bg-primary-600"></div>
            </label>
          </div>
          <div className="flex items-center justify-between">
            <div>
              <p className="font-medium">Build Failure</p>
              <p className="text-sm text-gray-500">Notify when builds fail (recommended)</p>
            </div>
            <label className="relative inline-flex items-center cursor-pointer">
              <input type="checkbox" className="sr-only peer" defaultChecked />
              <div className="w-11 h-6 bg-gray-200 peer-focus:outline-none peer-focus:ring-4 peer-focus:ring-primary-300 rounded-full peer peer-checked:after:translate-x-full peer-checked:after:border-white after:content-[''] after:absolute after:top-[2px] after:left-[2px] after:bg-white after:border-gray-300 after:border after:rounded-full after:h-5 after:w-5 after:transition-all peer-checked:bg-primary-600"></div>
            </label>
          </div>
          <div className="flex items-center justify-between">
            <div>
              <p className="font-medium">Build Started</p>
              <p className="text-sm text-gray-500">Notify when builds are queued or start running</p>
            </div>
            <label className="relative inline-flex items-center cursor-pointer">
              <input type="checkbox" className="sr-only peer" />
              <div className="w-11 h-6 bg-gray-200 peer-focus:outline-none peer-focus:ring-4 peer-focus:ring-primary-300 rounded-full peer peer-checked:after:translate-x-full peer-checked:after:border-white after:content-[''] after:absolute after:top-[2px] after:left-[2px] after:bg-white after:border-gray-300 after:border after:rounded-full after:h-5 after:w-5 after:transition-all peer-checked:bg-primary-600"></div>
            </label>
          </div>
        </CardContent>
      </Card>

      <Card className="border-red-200">
        <CardHeader>
          <h2 className="text-lg font-semibold text-red-600 flex items-center gap-2">
            <Trash2 className="h-5 w-5" />
            Danger Zone
          </h2>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="flex items-center justify-between p-4 bg-red-50 rounded-lg">
            <div>
              <p className="font-medium text-red-800">Delete All Data</p>
              <p className="text-sm text-red-600">Permanently delete all projects, builds, artifacts, and settings. This cannot be undone.</p>
            </div>
            <Button variant="danger">Delete Everything</Button>
          </div>
        </CardContent>
      </Card>
    </div>
  );
}