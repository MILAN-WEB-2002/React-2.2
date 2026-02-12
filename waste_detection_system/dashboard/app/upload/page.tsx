'use client'
import { useState } from 'react'
import { supabase } from '@/lib/supabaseClient'
import { Upload, FileVideo, CheckCircle, AlertCircle, RefreshCw } from 'lucide-react'
import { useRouter } from 'next/navigation'

export default function UploadPage() {
  const [file, setFile] = useState<File | null>(null)
  const [uploading, setUploading] = useState(false)
  const [message, setMessage] = useState<{ type: 'success' | 'error', text: string } | null>(null)
  const router = useRouter()

  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    if (e.target.files && e.target.files[0]) {
      setFile(e.target.files[0])
      setMessage(null)
    }
  }

  const handleUpload = async () => {
    if (!file) return

    setUploading(true)
    setMessage(null)

    try {
      const fileName = `${Date.now()}-${file.name}`
      const { data, error } = await supabase.storage
        .from('videos')
        .upload(fileName, file)

      if (error) throw error

      const videoUrl = `${process.env.NEXT_PUBLIC_SUPABASE_URL}/storage/v1/object/public/videos/${fileName}`

      // Insert into video_uploads table
      const { error: dbError } = await supabase
        .from('video_uploads')
        .insert({
          filename: fileName,
          video_url: videoUrl,
          status: 'pending'
        })

      if (dbError) throw dbError

      setMessage({ type: 'success', text: 'Video uploaded successfully! Processing will store results in the main dashboard.' })
      setFile(null)
      // Redirect after a delay? Or let user stay to upload more properly.
    } catch (error: any) {
      console.error('Upload error:', error)
      setMessage({ type: 'error', text: error.message || 'Error uploading video.' })
    } finally {
      setUploading(false)
    }
  }

  return (
    <div className="min-h-screen bg-neutral-900 text-white p-8 flex flex-col items-center justify-center">
      <div className="max-w-md w-full bg-neutral-800 rounded-xl p-8 border border-neutral-700 shadow-2xl">
        <div className="text-center mb-8">
          <div className="bg-neutral-700/50 w-16 h-16 rounded-full flex items-center justify-center mx-auto mb-4">
            <Upload size={32} className="text-blue-400" />
          </div>
          <h1 className="text-2xl font-bold mb-2">Upload Surveillance Footage</h1>
          <p className="text-neutral-400 text-sm">Upload MP4 video for AI analysis.</p>
        </div>

        <div className="space-y-6">
          <div className="border-2 border-dashed border-neutral-600 rounded-lg p-8 text-center hover:border-blue-500 transition-colors cursor-pointer relative">
            <input 
              type="file" 
              accept="video/mp4,video/x-m4v,video/*"
              onChange={handleFileChange}
              className="absolute inset-0 w-full h-full opacity-0 cursor-pointer"
            />
            {file ? (
              <div className="flex flex-col items-center gap-2">
                <FileVideo className="text-blue-400" size={32} />
                <span className="font-medium text-blue-200">{file.name}</span>
                <span className="text-xs text-neutral-500">{(file.size / (1024 * 1024)).toFixed(2)} MB</span>
              </div>
            ) : (
              <div className="flex flex-col items-center gap-2 text-neutral-400">
                <Upload size={24} />
                <span>Click to select or drag and drop</span>
                <span className="text-xs text-neutral-500">MP4, MOV up to 100MB</span>
              </div>
            )}
          </div>

          {message && (
            <div className={`p-4 rounded-lg flex items-center gap-3 ${
              message.type === 'success' ? 'bg-green-900/50 text-green-200 border border-green-800' : 'bg-red-900/50 text-red-200 border border-red-800'
            }`}>
              {message.type === 'success' ? <CheckCircle size={20} /> : <AlertCircle size={20} />}
              <p className="text-sm">{message.text}</p>
            </div>
          )}

          <button
            onClick={handleUpload}
            disabled={!file || uploading}
            className={`w-full py-3 rounded-lg font-medium flex items-center justify-center gap-2 transition-all ${
              !file || uploading 
                ? 'bg-neutral-700 text-neutral-500 cursor-not-allowed'
                : 'bg-blue-600 hover:bg-blue-500 text-white shadow-lg hover:shadow-blue-500/20'
            }`}
          >
            {uploading ? (
              <>
                <RefreshCw className="animate-spin" size={20} />
                Uploading...
              </>
            ) : (
              'Start Analysis'
            )}
          </button>
          
          <button 
             onClick={() => router.push('/')}
             className="w-full py-2 text-neutral-400 hover:text-white text-sm"
          >
            Back to Dashboard
          </button>
        </div>
      </div>
    </div>
  )
}
