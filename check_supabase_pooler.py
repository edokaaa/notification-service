"""
Check if Supabase connection pooler is accessible
"""
import socket
import sys

def check_pooler():
    """Check various Supabase connection options"""
    
    print("=" * 70)
    print("🔍 CHECKING SUPABASE CONNECTION OPTIONS")
    print("=" * 70)
    print()
    
    # Common Supabase pooler patterns
    project_ref = "hmjllsiiqvsibsluvtgy"
    
    pooler_hosts = [
        f"aws-0-us-west-1.pooler.supabase.com",
        f"aws-0-us-east-1.pooler.supabase.com",
        f"aws-0-eu-west-1.pooler.supabase.com",
        f"{project_ref}.pooler.supabase.com",
        f"db.{project_ref}.supabase.co",
    ]
    
    ports = [6543, 5432]  # 6543 is pooler port, 5432 is direct
    
    working_options = []
    
    for host in pooler_hosts:
        for port in ports:
            print(f"Testing: {host}:{port}")
            try:
                # Try DNS resolution
                addresses = socket.getaddrinfo(host, port, socket.AF_UNSPEC, socket.SOCK_STREAM)
                
                # Check if we have IPv4
                has_ipv4 = any(addr[0] == socket.AF_INET for addr in addresses)
                has_ipv6 = any(addr[0] == socket.AF_INET6 for addr in addresses)
                
                print(f"   DNS: ✅ (IPv4: {has_ipv4}, IPv6: {has_ipv6})")
                
                # Try to connect
                try:
                    sock = socket.create_connection((host, port), timeout=5)
                    print(f"   Connection: ✅")
                    sock.close()
                    working_options.append((host, port))
                except Exception as e:
                    print(f"   Connection: ❌ ({type(e).__name__})")
                    
            except socket.gaierror:
                print(f"   DNS: ❌ (Cannot resolve)")
            except Exception as e:
                print(f"   Error: {type(e).__name__}: {e}")
            
            print()
    
    print("=" * 70)
    if working_options:
        print("✅ FOUND WORKING OPTIONS:")
        print("=" * 70)
        for host, port in working_options:
            print(f"\n🎯 Option: {host}:{port}")
            print(f"   Connection string:")
            print(f"   postgresql+asyncpg://postgres:PASSWORD@{host}:{port}/postgres")
            if port == 6543:
                print(f"   (Add ?prepared_statements=false for pooler)")
    else:
        print("❌ NO WORKING OPTIONS FOUND")
        print("=" * 70)
        print("\n💡 Suggestions:")
        print("   1. Check your Supabase dashboard for the correct pooler URL")
        print("   2. Verify your internet connection")
        print("   3. Check if you're behind a firewall/VPN")
        print("   4. Try using a local PostgreSQL for development")
    
    print()
    return len(working_options) > 0

if __name__ == "__main__":
    try:
        success = check_pooler()
        sys.exit(0 if success else 1)
    except KeyboardInterrupt:
        print("\n\n⚠️  Interrupted")
        sys.exit(1)
    except Exception as e:
        print(f"\n\n❌ Error: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
