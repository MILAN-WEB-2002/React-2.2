'use client'
import { useEffect, useState } from 'react'
import { supabase } from '@/lib/supabaseClient'
import { Camera, Car, User, MapPin, Clock, AlertCircle } from 'lucide-react'

interface Incident {
  id: number
  created_at: string
  vehicle_number: string
  face_image_url: string
  vehicle_image_url: string
  full_image_url: string
  location: string
  confidence: number
  video_clip_url?: string
  source_video_upload_id?: number
}

interface VideoUpload {
    id: number
    filename: string
    status: string
    progress: number
    created_at: string
}

export default function Dashboard() {
  const [incidents, setIncidents] = useState<Incident[]>([])
  const [uploads, setUploads] = useState<VideoUpload[]>([])

  useEffect(() => {
    // 1. Fetch initial data
    const fetchIncidents = async () => {
      const { data, error } = await supabase
        .from('incidents')
        .select('*')
        .order('created_at', { ascending: false })
      
      if (error) console.error('Error fetching incidents:', error)
      else setIncidents(data || [])
    }

    const fetchUploads = async () => {
        const { data, error } = await supabase
            .from('video_uploads')
            .select('*')
            .in('status', ['pending', 'processing', 'error'])
            .order('created_at', { ascending: false })
        if (error) console.error('Error fetching uploads:', error)
        else setUploads(data || [])
    }

    fetchIncidents()
    fetchUploads()

    // 2. Subscribe to real-time updates
    const subscription = supabase
      .channel('incidents_channel')
      .on('postgres_changes', { event: 'INSERT', schema: 'public', table: 'incidents' }, (payload) => {
        console.log('New incident received!', payload)
        setIncidents((prev) => [payload.new as Incident, ...prev])
      })
      .on('postgres_changes', { event: '*', schema: 'public', table: 'video_uploads' }, (payload) => {
          console.log('Video upload update:', payload)
          if (payload.eventType === 'INSERT') {
              setUploads(prev => [payload.new as VideoUpload, ...prev])
          } else if (payload.eventType === 'UPDATE') {
              setUploads(prev => prev.map(u => u.id === (payload.new as VideoUpload).id ? payload.new as VideoUpload : u))
              // Remove completed ones after a delay or just filter in render?
              // Let's filter out completed ones from state to keep list clean
              if ((payload.new as VideoUpload).status === 'completed') {
                  setTimeout(() => {
                      setUploads(prev => prev.filter(u => u.id !== (payload.new as VideoUpload).id))
                  }, 5000)
              }
          }
      })
      .subscribe()

    return () => {
      subscription.unsubscribe()
    }
  }, [])

  return (
    <div className="min-h-screen bg-neutral-900 text-white p-8">
      <header className="mb-8 flex items-center justify-between">
        <div>
          <h1 className="text-3xl font-bold bg-gradient-to-r from-red-500 to-orange-500 bg-clip-text text-transparent">
            Waste Disposal Monitor
          </h1>
          <p className="text-neutral-400 mt-1">Live Feed • Surveillance System</p>
        </div>
        <div className="flex items-center gap-4">
            <a 
              href="/upload" 
              className="bg-blue-600 hover:bg-blue-500 text-white px-4 py-2 rounded-lg text-sm font-medium transition-colors flex items-center gap-2"
            >
               <Camera size={16} />
               Upload Video
            </a>
            <div className="bg-neutral-800 px-4 py-2 rounded-full border border-neutral-700 flex items-center gap-2">
               <div className="w-2 h-2 rounded-full bg-green-500 animate-pulse"></div>
               <span className="text-sm font-medium">System Active</span>
            </div>
        </div>
      </header>

      <div className="mb-8 space-y-4">
        {uploads.filter(u => u.status !== 'completed').map(upload => (
            <div key={upload.id} className="bg-neutral-800 border border-neutral-700 rounded-lg p-4 flex items-center justify-between">
                <div className="flex items-center gap-3">
                    <div className={`p-2 rounded-full ${upload.status === 'error' ? 'bg-red-500/20' : 'bg-blue-500/20'}`}>
                        {upload.status === 'error' ? <AlertCircle size={20} className="text-red-400" /> : <Camera size={20} className="text-blue-400" />}
                    </div>
                    <div>
                        <div className="font-medium">{upload.filename}</div>
                        <div className={`text-xs capitalize ${upload.status === 'error' ? 'text-red-400' : 'text-neutral-400'}`}>
                            {upload.status === 'error' ? 'Analysis Failed' : `${upload.status}... ${upload.progress}%`}
                        </div>
                    </div>
                </div>
                <div className="w-1/3 max-w-xs">
                    {upload.status !== 'error' ? (
                        <div className="h-2 bg-neutral-700 rounded-full overflow-hidden">
                            <div 
                               className="h-full bg-blue-500 transition-all duration-500" 
                               style={{ width: `${upload.progress}%` }}
                            ></div>
                        </div>
                    ) : (
                        <div className="h-2 bg-red-900/30 rounded-full overflow-hidden">
                             <div className="h-full bg-red-600 w-full"></div>
                        </div>
                    )}
                </div>
            </div>
        ))}
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-6">
        {incidents.map((incident) => (
          <div key={incident.id} className="bg-neutral-800 border border-neutral-700 rounded-xl overflow-hidden shadow-2xl hover:border-neutral-600 transition-colors">
            {/* Header: Timestamp & Location */}
            <div className="p-4 border-b border-neutral-700 bg-neutral-800/50 flex justify-between items-start">
               <div className="flex items-center gap-2 text-neutral-400 text-sm">
                  <Clock size={14} />
                  <span>{new Date(incident.created_at).toLocaleString()}</span>
               </div>
               {incident.location && (
                  <div className="flex items-center gap-1 text-xs bg-neutral-700 px-2 py-1 rounded text-neutral-300">
                    <MapPin size={12} />
                    {incident.location}
                  </div>
               )}
            </div>

            {/* Main Content: Images */}
            <div className="grid grid-cols-2 gap-0.5 bg-neutral-900">
              <div className="relative group aspect-square bg-black">
                <img 
                   src={incident.face_image_url || 'https://via.placeholder.com/150?text=No+Face'} 
                   alt="Suspect Face"
                   className="w-full h-full object-cover opacity-90 group-hover:opacity-100 transition-opacity"
                />
                <div className="absolute bottom-0 left-0 right-0 bg-black/60 p-1 text-xs text-center font-mono">PERSON</div>
              </div>
              <div className="relative group aspect-square bg-black">
                <img 
                   src={incident.vehicle_image_url || 'https://via.placeholder.com/150?text=No+Vehicle'} 
                   alt="Vehicle"
                   className="w-full h-full object-cover opacity-90 group-hover:opacity-100 transition-opacity"
                />
                <div className="absolute bottom-0 left-0 right-0 bg-black/60 p-1 text-xs text-center font-mono">VEHICLE</div>
              </div>
            </div>

             {/* Full Image Context */}
             <div className="relative aspect-video bg-black">
                <img 
                   src={incident.full_image_url} 
                   alt="Full Scene"
                   className="w-full h-full object-cover opacity-80 hover:opacity-100 transition-opacity"
                />
                <div className="absolute top-2 right-2 bg-black/70 px-2 py-1 rounded text-xs">Evidence</div>
             </div>


            {/* Footer: Details */}
            <div className="p-4">
              <div className="flex items-center justify-between mb-2">
                <span className="text-neutral-500 text-xs uppercase tracking-wider font-bold">Vehicle Plate</span>
                {incident.vehicle_number && incident.vehicle_number !== 'Unknown' ? (
                   <span className="text-yellow-400 font-mono text-xl font-bold tracking-widest border border-yellow-400/30 px-2 rounded bg-yellow-400/10">
                      {incident.vehicle_number}
                   </span>
                ) : (
                    <span className="text-neutral-600 font-mono text-sm italic">Not Detected</span>
                )}
              </div>
            </div>
          </div>
        ))}

        {incidents.length === 0 && (
           <div className="col-span-full py-20 text-center text-neutral-500 flex flex-col items-center">
              <div className="bg-neutral-800 p-4 rounded-full mb-4">
                <Camera size={48} className="opacity-20" />
              </div>
              <p>No incidents detected yet.</p>
              <p className="text-sm mt-2">Waiting for live data...</p>
           </div>
        )}
      </div>
    </div>
  )
}
